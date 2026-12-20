//go:build windows

package main

import (
	"archive/zip"
	"bytes"
	_ "embed"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

//go:embed runtime.zip
var payload []byte

func run() error {
	dir, err := os.MkdirTemp("", "DotaCoach-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	z, err := zip.NewReader(bytes.NewReader(payload), int64(len(payload)))
	if err != nil {
		return err
	}
	for _, f := range z.File {
		if !filepath.IsLocal(f.Name) {
			return fmt.Errorf("invalid path")
		}
		path := filepath.Join(dir, f.Name)
		if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
			return err
		}
		r, err := f.Open()
		if err != nil {
			return err
		}
		data, err := io.ReadAll(r)
		r.Close()
		if err != nil {
			return err
		}
		if err := os.WriteFile(path, data, 0600); err != nil {
			return err
		}
	}
	cmd := exec.Command(filepath.Join(dir, "pythonw.exe"), "-B", "desktop.py")
	cmd.Dir = dir
	if len(os.Args) == 2 && os.Args[1] == "--smoke-test" {
		cmd.Args = append(cmd.Args, "--smoke-test")
	}
	return cmd.Run()
}

func main() {
	if err := run(); err != nil {
		if len(os.Args) == 1 {
			text, _ := syscall.UTF16PtrFromString("Не удалось открыть Dota Coach. Проверьте свободное место и журнал в %LOCALAPPDATA%\\DotaCoach.\n" + err.Error())
			title, _ := syscall.UTF16PtrFromString("Dota Coach")
			syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(text)), uintptr(unsafe.Pointer(title)), 16)
		}
		os.Exit(1)
	}
}
