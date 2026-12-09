package main

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

var (
	kernel           = syscall.NewLazyDLL("kernel32.dll")
	user             = syscall.NewLazyDLL("user32.dll")
	createJob        = kernel.NewProc("CreateJobObjectW")
	setJob           = kernel.NewProc("SetInformationJobObject")
	assignJob        = kernel.NewProc("AssignProcessToJobObject")
	resumeThread     = kernel.NewProc("ResumeThread")
	enumerateWindows = user.NewProc("EnumWindows")
	windowProcessID  = user.NewProc("GetWindowThreadProcessId")
	postMessage      = user.NewProc("PostMessageW")
	messageBox       = user.NewProc("MessageBoxW")
)

func registeredBrowser(root syscall.Handle, view uint32, name string) string {
	subkey, _ := syscall.UTF16PtrFromString(`SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\` + name)
	var key syscall.Handle
	if err := syscall.RegOpenKeyEx(root, subkey, 0, syscall.KEY_QUERY_VALUE|view, &key); err != nil {
		return ""
	}
	defer syscall.RegCloseKey(key)
	var typ, size uint32
	if err := syscall.RegQueryValueEx(key, nil, nil, &typ, nil, &size); err != nil || typ != syscall.REG_SZ || size < 2 || size > 65536 {
		return ""
	}
	value := make([]uint16, (size+1)/2)
	if err := syscall.RegQueryValueEx(key, nil, nil, &typ, (*byte)(unsafe.Pointer(&value[0])), &size); err != nil {
		return ""
	}
	return strings.Trim(syscall.UTF16ToString(value), `"`)
}

func findBrowser() (string, error) {
	for _, product := range []struct{ exe, folder string }{
		{"msedge.exe", `Microsoft\Edge\Application`}, {"chrome.exe", `Google\Chrome\Application`},
	} {
		var paths []string
		for _, root := range []syscall.Handle{syscall.HKEY_CURRENT_USER, syscall.HKEY_LOCAL_MACHINE} {
			for _, view := range []uint32{syscall.KEY_WOW64_64KEY, syscall.KEY_WOW64_32KEY} {
				paths = append(paths, registeredBrowser(root, view, product.exe))
			}
		}
		for _, variable := range []string{"ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"} {
			if dir := os.Getenv(variable); dir != "" {
				paths = append(paths, filepath.Join(dir, product.folder, product.exe))
			}
		}
		for _, exe := range paths {
			if filepath.IsAbs(exe) && strings.EqualFold(filepath.Base(exe), product.exe) {
				if info, err := os.Stat(exe); err == nil && info.Mode().IsRegular() {
					return exe, nil
				}
			}
		}
	}
	return "", errors.New("未找到已安装的 Microsoft Edge 或 Google Chrome。请使用已安装其中一种浏览器的 Windows 电脑。")
}

// Mirrors the Win32 JOBOBJECT_EXTENDED_LIMIT_INFORMATION layout on Windows x64.
// An unnamed, non-inheritable job confines this launch and its Chromium helper processes.
type jobLimits struct {
	perProcessTime, perJobTime                                 int64
	flags                                                      uint32
	minWorking, maxWorking                                     uintptr
	activeProcesses                                            uint32
	affinity                                                   uintptr
	priorityClass, schedulingClass                             uint32
	ioCounters                                                 [6]uint64
	processMemory, jobMemory, peakProcessMemory, peakJobMemory uintptr
}

type browserWindow struct {
	job, process syscall.Handle
	pid          uint32
	done         chan struct{}
}

func launchBrowser(exe, profile, url string) (*browserWindow, error) {
	job, _, err := createJob.Call(0, 0)
	if job == 0 {
		return nil, err
	}
	limits := jobLimits{flags: 0x2000} // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
	ok, _, err := setJob.Call(job, 9, uintptr(unsafe.Pointer(&limits)), unsafe.Sizeof(limits))
	if ok == 0 {
		syscall.CloseHandle(syscall.Handle(job))
		return nil, err
	}
	args := []string{exe, "--app=" + url, "--user-data-dir=" + profile, "--no-first-run",
		"--no-default-browser-check", "--disable-background-mode", "--disable-background-networking", "--disable-sync", "--disable-extensions"}
	for i := range args {
		args[i] = syscall.EscapeArg(args[i])
	}
	program, _ := syscall.UTF16PtrFromString(exe)
	command, _ := syscall.UTF16PtrFromString(strings.Join(args, " "))
	var si syscall.StartupInfo
	si.Cb = uint32(unsafe.Sizeof(si))
	var pi syscall.ProcessInformation
	// Create suspended so that child processes cannot start outside the job before assignment.
	if err := syscall.CreateProcess(program, command, nil, nil, false, 0x00000004, nil, nil, &si, &pi); err != nil {
		syscall.CloseHandle(syscall.Handle(job))
		return nil, fmt.Errorf("无法启动浏览器：%w", err)
	}
	defer syscall.CloseHandle(pi.Thread)
	ok, _, err = assignJob.Call(job, uintptr(pi.Process))
	if ok != 0 {
		var count uintptr
		count, _, err = resumeThread.Call(uintptr(pi.Thread))
		if uint32(count) != 0xffffffff {
			window := &browserWindow{syscall.Handle(job), pi.Process, pi.ProcessId, make(chan struct{})}
			go func() {
				_, _ = syscall.WaitForSingleObject(window.process, syscall.INFINITE)
				close(window.done)
			}()
			return window, nil
		}
	}
	_ = syscall.TerminateProcess(pi.Process, 1)
	_, _ = syscall.WaitForSingleObject(pi.Process, syscall.INFINITE)
	syscall.CloseHandle(pi.Process)
	syscall.CloseHandle(syscall.Handle(job))
	return nil, fmt.Errorf("无法建立独立的浏览器会话：%w", err)
}

var isWindowVisible = user.NewProc("IsWindowVisible")

var findVisible = syscall.NewCallback(func(hwnd uintptr, wantedPID uintptr) uintptr {
	var pid uint32
	windowProcessID.Call(hwnd, uintptr(unsafe.Pointer(&pid)))
	if uintptr(pid) == wantedPID {
		if visible, _, _ := isWindowVisible.Call(hwnd); visible != 0 {
			return 0 // Stop enumeration when this process has a visible window.
		}
	}
	return 1
})

func (w *browserWindow) visible() bool {
	completed, _, _ := enumerateWindows.Call(findVisible, uintptr(w.pid))
	return completed == 0
}

var requestClose = syscall.NewCallback(func(hwnd uintptr, wantedPID uintptr) uintptr {
	var pid uint32
	windowProcessID.Call(hwnd, uintptr(unsafe.Pointer(&pid)))
	if uintptr(pid) == wantedPID {
		postMessage.Call(hwnd, 0x0010, 0, 0) // WM_CLOSE
	}
	return 1
})

func (w *browserWindow) close() {
	select {
	case <-w.done:
	default:
		enumerateWindows.Call(requestClose, uintptr(w.pid))
		select {
		case <-w.done:
		case <-time.After(2 * time.Second):
		}
	}
	// Close remaining helpers in our private job, then release the profile.
	syscall.CloseHandle(w.job)
	<-w.done
	syscall.CloseHandle(w.process)
}

func showError(msg string) {
	title, _ := syscall.UTF16PtrFromString("Atelier65 USB13 键盘配置")
	text, _ := syscall.UTF16PtrFromString(msg)
	messageBox.Call(0, uintptr(unsafe.Pointer(text)), uintptr(unsafe.Pointer(title)), 0x10)
	runtime.KeepAlive(text)
	runtime.KeepAlive(title)
}
