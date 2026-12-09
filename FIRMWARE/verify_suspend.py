"""Exercise the release firmware's PC10 output across a ChibiOS suspend race."""

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP


def verify_suspend(firmware, symbol):
    # Cortex-M memory map and GPIOC bit set/reset register from STM32 RM0390.
    flash, ram, gpio = 0x08000000, 0x20000000, 0x40020800
    return_pc = flash + 0x7FFFC
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    cpu.mem_map(flash, 0x80000)
    cpu.mem_map(ram, 0x20000)
    cpu.mem_map(gpio & ~0xFFF, 0x1000)
    cpu.mem_write(flash, bytes(firmware))

    enabled = None

    def bsrr(_cpu, _access, address, size, value, _data):
        nonlocal enabled
        written = value << (8 * (address - gpio - 0x18))
        if written & (1 << 10):
            enabled = True
        if written & (1 << 26):
            enabled = False

    cpu.hook_add(UC_HOOK_MEM_WRITE, bsrr, begin=gpio + 0x18, end=gpio + 0x1B)

    def call(name, r0=0, r1=0):
        cpu.reg_write(UC_ARM_REG_R0, r0)
        cpu.reg_write(UC_ARM_REG_R1, r1)
        cpu.reg_write(UC_ARM_REG_SP, ram + 0x1FF00)
        cpu.reg_write(UC_ARM_REG_LR, return_pc | 1)
        cpu.emu_start(symbol(name) | 1, return_pc, count=10000)
        if cpu.reg_read(UC_ARM_REG_PC) != return_pc:
            raise ValueError(f"ARM suspend replay did not return from {name}")

    def expect(wanted, step):
        if enabled is not wanted:
            raise ValueError(f"{step}: expected PC10={int(wanted)}, observed {enabled}")

    # Pressed keyrecord_t (all boolean bytes true); Fn+L code is checked against the ELF keymap.
    keyrecord = ram + 0x1F000
    cpu.mem_write(keyrecord, bytes([1]) * 64)
    call("keyboard_pre_init_user")
    call("usb_device_state_init")
    call("process_record_user", 0x7E00, keyrecord)
    expect(False, "Fn+L before configuration")
    call("usb_device_state_set_configuration", 1, 1)
    expect(False, "initial configuration")
    call("process_record_user", 0x7E00, keyrecord)
    expect(True, "configured Fn+L")

    # Model the hardware/RTOS boundary only. The QMK queue, protocol_pre_task,
    # suspend_power_down and GPIO callbacks execute as compiled in the release BIN.
    driver = symbol("USBD1")
    cpu.mem_write(driver, bytes([4]))  # USB_ACTIVE, hal_usb.h in the pinned ChibiOS
    readings = []

    def suspend_irq(_cpu, _address, _size, _data):
        cpu.mem_write(driver, bytes([5]))  # USB_SUSPENDED
        cpu.mem_write(symbol("event_queue"), bytes([4]))  # USB_EVENT_SUSPEND
        cpu.mem_write(symbol("event_queue_head"), bytes([1]))

    def arm_irq(_cpu, _address, _size, _data):
        after_drain = cpu.reg_read(UC_ARM_REG_LR) & ~1
        cpu.hook_add(UC_HOOK_CODE, suspend_irq, begin=after_drain, end=after_drain)

    def sleep(_cpu, _address, _size, _data):
        if cpu.mem_read(symbol("event_queue_head"), 1) == cpu.mem_read(symbol("event_queue_tail"), 1):
            raise ValueError("The suspend IRQ was not pending at the first sleep")
        readings.append(enabled)
        cpu.mem_write(driver, bytes([4]))  # host resumes while the scheduler is asleep
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def no_pressed_key(_cpu, _address, _size, _data):
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for name, handler in [("usb_event_queue_task", arm_irq), ("chThdSleep", sleep),
                          ("suspend_wakeup_condition", no_pressed_key)]:
        pc = symbol(name) & ~1
        cpu.hook_add(UC_HOOK_CODE, handler, begin=pc, end=pc)
    call("protocol_pre_task")
    if readings != [False]:
        raise ValueError(f"PC10 at first sleep with the USB notification still queued: {readings}")
    call("usb_device_state_set_suspend", 1, 1)
    expect(False, "suspend notification")
    call("usb_device_state_set_resume", 0, 0)
    expect(False, "resume without configuration")
    call("usb_device_state_set_resume", 1, 1)
    expect(True, "restore configured backlight preference")
    call("usb_device_state_set_reset")
    expect(False, "bus reset")
    return {"method": "Cortex-M Thumb emulation of release image, simulated USB IRQ and RTOS sleep",
            "backlight_gpio": "PC10", "preconfiguration_toggle_ignored": True,
            "low_at_first_sleep_before_suspend_notification": True,
            "unconfigured_resume_off": True, "configured_resume_restores_preference": True,
            "bus_reset_off": True}
