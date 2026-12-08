// Litera.exe: the Windows launcher.
//
// Double-click and Litera opens in its own window; close the window and every
// process it started is gone. On the first run it installs the runtime into
// <Litera folder>\runtime.
//
//  1. Ensure a single instance (a second launch just opens another window).
//  2. Run scripts\setup.ps1 if the runtime is missing or out of date.
//  3. Start the Python server hidden, on a free localhost port.
//  4. Open Microsoft Edge (or Chrome) in app mode with a private profile kept
//     in data\window, showing a splash page until the server answers.
//  5. When the window closes, exit. A kill-on-close job object takes the
//     server and the browser down with the launcher, even after a crash.
//
// Build (from any OS):
//
//	GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "-H windowsgui -s -w" -o ../Litera.exe .
package main

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"
)

const (
	appName       = "Litera"
	serverTimeout = 90 * time.Second
	quickExit     = 6 * time.Second // a browser that exits this fast handed the window to another process

	restartExitCode = 3 // the server wants to be started again (see litera/server.py)
)

type app struct {
	root    string
	runtime string
	data    string
	logFile *os.File
}

func main() {
	exe, err := os.Executable()
	if err != nil {
		fatal("Litera could not find its own folder.", err)
	}
	root := filepath.Dir(exe)
	a := &app{root: root, runtime: filepath.Join(root, "runtime"), data: filepath.Join(root, "data")}
	a.openLog()
	defer a.logFile.Close()
	log.Printf("Litera launcher starting in %s", root)

	if _, err := os.Stat(filepath.Join(root, "litera", "server.py")); err != nil {
		fatal("Litera dosyaları eksik. Litera.exe, Litera klasörünün içinde olmalı.\n\n"+
			"Litera files are missing. Keep Litera.exe inside the Litera folder.", err)
	}

	// Everything started from here on belongs to this job and dies with the launcher.
	if err := joinKillOnCloseJob(); err != nil {
		log.Printf("job object unavailable: %v", err)
	}

	first, err := singleInstance(root)
	if err != nil {
		log.Printf("single instance check failed: %v", err)
	}
	if !first {
		a.focusExisting()
		return
	}

	if !a.runtimeReady() {
		if err := a.runSetup(); err != nil || !a.runtimeReady() {
			if err == nil {
				err = errors.New("runtime still incomplete after setup")
			}
			fatal("Kurulum tamamlanamadı. İnternet bağlantını kontrol edip Litera.exe'yi tekrar aç.\n"+
				"Ayrıntılar: data\\logs\\setup.log\n\n"+
				"Setup did not finish. Check your connection and open Litera.exe again.", err)
		}
	}

	port, err := freePort()
	if err != nil {
		fatal("Boş bir port bulunamadı.\n\nNo free local port was found.", err)
	}
	server, serverDone, err := a.startServer(port)
	if err != nil {
		fatal("Litera sunucusu başlatılamadı.\nAyrıntılar: data\\logs\\server.log\n\n"+
			"The Litera server could not start.", err)
	}
	_ = os.WriteFile(filepath.Join(a.data, "port"), []byte(strconv.Itoa(port)), 0o644)
	defer os.Remove(filepath.Join(a.data, "port"))

	appURL := fmt.Sprintf("http://127.0.0.1:%d/", port)
	browser := findBrowser()
	var windowDone <-chan error
	var opened time.Time
	if browser != "" {
		splash := a.splashURL(port)
		windowDone, err = a.openAppWindow(browser, splash)
		opened = time.Now()
		if err != nil {
			log.Printf("app window failed: %v", err)
			browser = ""
		}
	}
	if browser == "" {
		// No Chromium browser: wait for the server, then use the default browser.
		if !waitForServer(port, serverTimeout, serverDone) {
			fatal("Litera sunucusu yanıt vermedi.\nAyrıntılar: data\\logs\\server.log\n\n"+
				"The Litera server did not respond.", errors.New("health check timed out"))
		}
		openDefaultBrowser(appURL)
	}

	// Wait for the window to close or the server to stop. A server that exits
	// with restartExitCode asked to be started again (new settings, updated
	// code); the window stays open and reconnects by itself.
	for {
		select {
		case err := <-serverDone:
			if exitCode(err) != restartExitCode {
				log.Printf("server exited: %v", err)
				goto done
			}
			log.Printf("server asked for a restart")
			if !a.runtimeReady() {
				if err := a.runSetup(); err != nil {
					log.Printf("setup during restart failed: %v", err)
				}
			}
			server, serverDone, err = a.startServer(port)
			if err != nil {
				fatal("Litera sunucusu yeniden başlatılamadı.\nAyrıntılar: data\\logs\\server.log\n\n"+
					"The Litera server could not restart.", err)
			}
		case err := <-windowDone:
			windowDone = nil
			log.Printf("window process exited after %s: %v", time.Since(opened).Round(time.Millisecond), err)
			if time.Since(opened) >= quickExit {
				goto done
			}
			// The browser passed the window to an existing process; the page
			// itself tells the server when it closes, so wait for the server.
		}
	}
done:
	if server.Process != nil {
		_ = server.Process.Kill()
	}
	log.Printf("Litera launcher exiting")
}

// ---------------------------------------------------------------- runtime ---

func (a *app) python() string    { return filepath.Join(a.runtime, "python", "python.exe") }
func (a *app) tesseract() string { return filepath.Join(a.runtime, "tesseract", "tesseract.exe") }

// runtimeReady reports whether setup finished for the current requirements.txt.
func (a *app) runtimeReady() bool {
	for _, p := range []string{a.python(), a.tesseract(), filepath.Join(a.runtime, "tessdata", "osd.traineddata")} {
		if _, err := os.Stat(p); err != nil {
			log.Printf("runtime not ready: missing %s", p)
			return false
		}
	}
	marker, err := os.ReadFile(filepath.Join(a.runtime, ".ready"))
	if err != nil {
		log.Printf("runtime not ready: no .ready marker")
		return false
	}
	want, err := fileSHA256(filepath.Join(a.root, "requirements.txt"))
	if err != nil {
		return true // nothing to compare against; the runtime itself is there
	}
	if !strings.EqualFold(strings.TrimSpace(string(marker)), want) {
		log.Printf("runtime out of date: requirements.txt changed")
		return false
	}
	return true
}

func (a *app) runSetup() error {
	script := filepath.Join(a.root, "scripts", "setup.ps1")
	log.Printf("running setup: %s", script)
	cmd := exec.Command(powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-Root", a.root)
	cmd.Dir = a.root
	cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: createNewConsole}
	err := cmd.Run()
	log.Printf("setup finished: %v", err)
	return err
}

func (a *app) startServer(port int) (*exec.Cmd, <-chan error, error) {
	logPath := filepath.Join(a.data, "logs", "server.log")
	out, err := os.OpenFile(logPath, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o644)
	if err != nil {
		return nil, nil, err
	}
	cmd := exec.Command(a.python(), "-m", "litera.server", "--port", strconv.Itoa(port), "--managed")
	cmd.Dir = a.root
	cmd.Stdout, cmd.Stderr = out, out
	pathParts := []string{filepath.Join(a.runtime, "tesseract"), filepath.Join(a.runtime, "python"),
		filepath.Join(a.runtime, "python", "Scripts")}
	cmd.Env = append(os.Environ(),
		"PATH="+strings.Join(pathParts, ";")+";"+os.Getenv("PATH"),
		"LITERA_HOME="+a.root,
		"LITERA_TESSERACT="+a.tesseract(),
		"LITERA_TESSDATA="+filepath.Join(a.runtime, "tessdata"),
		"PYTHONUTF8=1",
		"PYTHONNOUSERSITE=1",
		"PYTHONDONTWRITEBYTECODE=1",
	)
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNoWindow}
	if err := cmd.Start(); err != nil {
		out.Close()
		return nil, nil, err
	}
	log.Printf("server pid %d on port %d", cmd.Process.Pid, port)
	done := make(chan error, 1)
	go func() { done <- cmd.Wait(); out.Close() }()
	return cmd, done, nil
}

// ---------------------------------------------------------------- window ---

func findBrowser() string {
	var candidates []string
	for _, base := range []string{os.Getenv("ProgramFiles(x86)"), os.Getenv("ProgramFiles"), os.Getenv("LocalAppData")} {
		if base == "" {
			continue
		}
		candidates = append(candidates,
			filepath.Join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
			filepath.Join(base, "Google", "Chrome", "Application", "chrome.exe"),
			filepath.Join(base, "BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
		)
	}
	for _, c := range candidates {
		if _, err := os.Stat(c); err == nil {
			return c
		}
	}
	return ""
}

func (a *app) splashURL(port int) string {
	splash := filepath.ToSlash(filepath.Join(a.root, "web", "splash.html"))
	u := url.URL{Scheme: "file", Path: "/" + splash, RawQuery: "port=" + strconv.Itoa(port)}
	return u.String()
}

func (a *app) openAppWindow(browser, target string) (<-chan error, error) {
	profile := filepath.Join(a.data, "window")
	_ = os.MkdirAll(profile, 0o755)
	args := []string{
		"--app=" + target,
		"--user-data-dir=" + profile,
		"--window-size=1360,880",
		"--no-first-run",
		"--no-default-browser-check",
		"--disable-sync",
		"--disable-extensions",
		"--disable-background-mode",
		"--disable-features=Translate,msEdgeSidebarV2,msUndersideButton,msEdgeShoppingUI",
		"--edge-skip-compat-layer-relaunch",
	}
	cmd := exec.Command(browser, args...)
	if err := cmd.Start(); err != nil {
		return nil, err
	}
	log.Printf("window: %s pid %d", filepath.Base(browser), cmd.Process.Pid)
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	return done, nil
}

// focusExisting opens a new window on the instance that is already running.
func (a *app) focusExisting() {
	raw, err := os.ReadFile(filepath.Join(a.data, "port"))
	port, convErr := strconv.Atoi(strings.TrimSpace(string(raw)))
	if err != nil || convErr != nil || !healthy(port) {
		messageBox("Litera zaten açılıyor, lütfen birkaç saniye bekle.\n\nLitera is already starting, please wait a moment.", mbIconInfo)
		return
	}
	if browser := findBrowser(); browser != "" {
		cmd := exec.Command(browser, "--app="+fmt.Sprintf("http://127.0.0.1:%d/", port),
			"--user-data-dir="+filepath.Join(a.data, "window"))
		cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: createBreakawayFromJob}
		_ = cmd.Start()
		return
	}
	openDefaultBrowser(fmt.Sprintf("http://127.0.0.1:%d/", port))
}

func openDefaultBrowser(target string) {
	cmd := exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", target)
	// The user's own browser must not be closed together with Litera.
	cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: createBreakawayFromJob}
	if err := cmd.Start(); err != nil {
		log.Printf("default browser: %v", err)
	}
}

// ---------------------------------------------------------------- helpers ---

func exitCode(err error) int {
	if err == nil {
		return 0
	}
	var exitErr *exec.ExitError
	if errors.As(err, &exitErr) {
		return exitErr.ExitCode()
	}
	return -1
}

func healthy(port int) bool {
	client := http.Client{Timeout: 2 * time.Second}
	resp, err := client.Get(fmt.Sprintf("http://127.0.0.1:%d/api/health", port))
	if err != nil {
		return false
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, resp.Body)
	return resp.StatusCode == http.StatusOK
}

func waitForServer(port int, timeout time.Duration, serverDone <-chan error) bool {
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		select {
		case <-serverDone:
			return false
		default:
		}
		if healthy(port) {
			return true
		}
		time.Sleep(300 * time.Millisecond)
	}
	return false
}

// preferredPort keeps Litera's address the same from one run to the next, so
// a phone that opened it over Wi-Fi (or saved it to its home screen) finds it
// again. Another free port is used when it is taken.
const preferredPort = 8765

func freePort() (int, error) {
	if l, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", preferredPort)); err == nil {
		l.Close()
		return preferredPort, nil
	}
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return 0, err
	}
	defer l.Close()
	return l.Addr().(*net.TCPAddr).Port, nil
}

func fileSHA256(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return strings.ToUpper(hex.EncodeToString(h.Sum(nil))), nil
}

func powershell() string {
	sys := os.Getenv("SystemRoot")
	if sys == "" {
		sys = `C:\Windows`
	}
	p := filepath.Join(sys, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
	if _, err := os.Stat(p); err == nil {
		return p
	}
	return "powershell.exe"
}

func (a *app) openLog() {
	dir := filepath.Join(a.data, "logs")
	_ = os.MkdirAll(dir, 0o755)
	path := filepath.Join(dir, "launcher.log")
	// Start a fresh log once it grows large; otherwise append, so a second
	// launch never wipes the log of the instance that is already running.
	if info, err := os.Stat(path); err == nil && info.Size() > 512*1024 {
		_ = os.Rename(path, path+".old")
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
	if err != nil {
		f, _ = os.Open(os.DevNull)
	}
	a.logFile = f
	log.SetOutput(f)
	log.SetFlags(log.LstdFlags | log.Lmicroseconds)
}

func fatal(message string, err error) {
	log.Printf("fatal: %s: %v", strings.ReplaceAll(message, "\n", " "), err)
	messageBox(message, mbIconError)
	os.Exit(1)
}
