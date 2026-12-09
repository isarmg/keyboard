package main

import (
	"context"
	"embed"
	"errors"
	"fmt"
	"io/fs"
	"net"
	"net/http"
	"os"
	"sync"
	"time"
)

//go:embed web/*
var content embed.FS

func run() (result error) {
	browser, err := findBrowser()
	if err != nil {
		return err
	}
	assets, err := fs.Sub(content, "web")
	if err != nil {
		return err
	}
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return fmt.Errorf("无法打开本机回环端口：%w", err)
	}
	defer listener.Close()
	profile, err := os.MkdirTemp("", "Atelier65-USB13-Configurator-")
	if err != nil {
		return fmt.Errorf("无法创建本次运行的临时目录：%w", err)
	}
	defer func() {
		// Defender or the browser's file handles may briefly delay deletion.
		for i := 0; i < 15; i++ {
			if err = os.RemoveAll(profile); err == nil {
				return
			}
			time.Sleep(100 * time.Millisecond)
		}
		result = errors.Join(result, fmt.Errorf("临时目录清理失败 %s：%w", profile, err))
	}()
	quitting := make(chan struct{})
	stop := sync.OnceFunc(func() { close(quitting) })
	host := listener.Addr().String()
	server := &http.Server{Handler: appHandler(host, assets, stop), ReadHeaderTimeout: 5 * time.Second, IdleTimeout: 30 * time.Second, MaxHeaderBytes: 16384}
	serverDone := make(chan error, 1)
	go func() { serverDone <- server.Serve(listener) }()
	defer func() {
		ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		defer cancel()
		if err := server.Shutdown(ctx); err != nil {
			_ = server.Close()
		}
	}()
	window, err := launchBrowser(browser, profile, "http://"+host+"/")
	if err != nil {
		return err
	}
	defer window.close()
	// Some managed browsers keep background processes alive after the user closes
	// their last window. Observe the application window as well as its process.
	poll := time.NewTicker(500 * time.Millisecond)
	defer poll.Stop()
	started := time.Now()
	var lastVisible time.Time
	for {
		select {
		case <-window.done:
			return nil
		case <-quitting:
			return nil
		case err := <-serverDone:
			if errors.Is(err, http.ErrServerClosed) {
				return nil
			}
			return err
		case now := <-poll.C:
			if window.visible() {
				lastVisible = now
			} else if !lastVisible.IsZero() && now.Sub(lastVisible) > 2*time.Second {
				return nil
			} else if lastVisible.IsZero() && now.Sub(started) > 45*time.Second {
				return errors.New("浏览器未在 45 秒内打开配置窗口。请确认该浏览器允许打开本机应用窗口。")
			}
		}
	}
}

func main() {
	if err := run(); err != nil {
		showError(err.Error())
	}
}
