//go:build windows

package main

import (
	"crypto/sha1"
	"encoding/hex"
	"strings"
	"syscall"
	"unsafe"
)

const (
	createNewConsole       = 0x00000010
	createNoWindow         = 0x08000000
	createBreakawayFromJob = 0x01000000

	mbIconError = 0x00000010
	mbIconInfo  = 0x00000040

	errorAlreadyExists = 183

	jobObjectExtendedLimitInformation = 9
	jobObjectLimitKillOnJobClose      = 0x00002000
	jobObjectLimitBreakawayOK         = 0x00000800
)

var (
	kernel32                     = syscall.NewLazyDLL("kernel32.dll")
	user32                       = syscall.NewLazyDLL("user32.dll")
	procCreateJobObjectW         = kernel32.NewProc("CreateJobObjectW")
	procSetInformationJobObject  = kernel32.NewProc("SetInformationJobObject")
	procAssignProcessToJobObject = kernel32.NewProc("AssignProcessToJobObject")
	procGetCurrentProcess        = kernel32.NewProc("GetCurrentProcess")
	procCreateMutexW             = kernel32.NewProc("CreateMutexW")
	procMessageBoxW              = user32.NewProc("MessageBoxW")
)

type ioCounters struct {
	ReadOperationCount, WriteOperationCount, OtherOperationCount uint64
	ReadTransferCount, WriteTransferCount, OtherTransferCount    uint64
}

type jobBasicLimitInformation struct {
	PerProcessUserTimeLimit int64
	PerJobUserTimeLimit     int64
	LimitFlags              uint32
	MinimumWorkingSetSize   uintptr
	MaximumWorkingSetSize   uintptr
	ActiveProcessLimit      uint32
	Affinity                uintptr
	PriorityClass           uint32
	SchedulingClass         uint32
}

type jobExtendedLimitInformation struct {
	BasicLimitInformation jobBasicLimitInformation
	IoInfo                ioCounters
	ProcessMemoryLimit    uintptr
	JobMemoryLimit        uintptr
	PeakProcessMemoryUsed uintptr
	PeakJobMemoryUsed     uintptr
}

// jobHandle is kept open for the lifetime of the process; when the launcher
// exits (or crashes) Windows closes it and kills every process in the job.
var jobHandle uintptr

func joinKillOnCloseJob() error {
	h, _, err := procCreateJobObjectW.Call(0, 0)
	if h == 0 {
		return err
	}
	var info jobExtendedLimitInformation
	info.BasicLimitInformation.LimitFlags = jobObjectLimitKillOnJobClose | jobObjectLimitBreakawayOK
	ok, _, err := procSetInformationJobObject.Call(h, jobObjectExtendedLimitInformation,
		uintptr(unsafe.Pointer(&info)), unsafe.Sizeof(info))
	if ok == 0 {
		return err
	}
	self, _, _ := procGetCurrentProcess.Call()
	ok, _, err = procAssignProcessToJobObject.Call(h, self)
	if ok == 0 {
		return err
	}
	jobHandle = h
	return nil
}

// singleInstance returns true for the first Litera running from this folder.
var mutexHandle uintptr

func singleInstance(root string) (bool, error) {
	sum := sha1.Sum([]byte(strings.ToLower(root)))
	name, err := syscall.UTF16PtrFromString(`Local\Litera-` + hex.EncodeToString(sum[:8]))
	if err != nil {
		return true, err
	}
	h, _, callErr := procCreateMutexW.Call(0, 0, uintptr(unsafe.Pointer(name)))
	if h == 0 {
		return true, callErr
	}
	mutexHandle = h
	if errno, ok := callErr.(syscall.Errno); ok && errno == errorAlreadyExists {
		return false, nil
	}
	return true, nil
}

func messageBox(text string, icon uintptr) {
	t, _ := syscall.UTF16PtrFromString(text)
	c, _ := syscall.UTF16PtrFromString(appName)
	_, _, _ = procMessageBoxW.Call(0, uintptr(unsafe.Pointer(t)), uintptr(unsafe.Pointer(c)), icon)
}
