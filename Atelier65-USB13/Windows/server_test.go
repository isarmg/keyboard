package main

import (
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
	"testing/fstest"
)

func TestAppBoundaries(t *testing.T) {
	host := "127.0.0.1:54123"
	origin := "http://" + host
	files := fstest.MapFS{"index.html": {Data: []byte("keyboard")}, "config.mjs": {Data: []byte("export {}")}}
	for _, tc := range []struct {
		name, method, requestHost, requestOrigin, path string
		status                                         int
		exit                                           bool
	}{
		{"home", "GET", host, "", "/", 200, false},
		{"assets", "GET", host, origin, "/config.mjs", 200, false},
		{"head", "HEAD", host, "", "/config.mjs", 200, false},
		{"missing", "GET", host, "", "/private.txt", 404, false},
		{"directory", "GET", host, "", "/.", 404, false},
		{"outside assets", "GET", host, "", "/../go.mod", 404, false},
		{"windows separator", "GET", host, "", "/x%5C..%5Cgo.mod", 404, false},
		{"foreign host", "GET", "localhost:54123", "", "/", 403, false},
		{"other origin", "GET", host, "http://localhost:54123", "/config.mjs", 403, false},
		{"get exit", "GET", host, origin, "/exit", 405, false},
		{"cross origin exit", "POST", host, "https://example.org", "/exit", 403, false},
		{"missing origin exit", "POST", host, "", "/exit", 403, false},
		{"misdirected exit", "POST", "127.0.0.1:3999", origin, "/exit", 403, false},
		{"post asset", "POST", host, origin, "/config.mjs", 405, false},
		{"quit", "POST", host, origin, "/exit", 204, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			called := false
			handler := appHandler(host, files, func() { called = true })
			req := httptest.NewRequest(tc.method, origin+tc.path, nil)
			req.Host = tc.requestHost
			if tc.requestOrigin != "" {
				req.Header.Set("Origin", tc.requestOrigin)
			}
			rec := httptest.NewRecorder()
			handler.ServeHTTP(rec, req)
			if rec.Code != tc.status || called != tc.exit {
				t.Fatalf("status=%d, exit=%v", rec.Code, called)
			}
			if tc.method == "HEAD" && rec.Body.Len() != 0 {
				t.Fatal("HEAD included a body")
			}
		})
	}
}

func TestReleaseWebFilesOnLoopback(t *testing.T) {
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	host := listener.Addr().String()
	srv := &http.Server{Handler: appHandler(host, os.DirFS("web"), func() {})}
	go func() { _ = srv.Serve(listener) }()
	defer srv.Close()
	for route, want := range map[string]string{"/": "text/html", "/app.js": "text/javascript", "/protocol.mjs": "text/javascript", "/keycodes.mjs": "text/javascript", "/style.css": "text/css", "/layout.json": "application/json"} {
		res, err := http.Get("http://" + host + route)
		if err != nil {
			t.Fatal(err)
		}
		res.Body.Close()
		if res.StatusCode != 200 || res.ContentLength <= 0 || !strings.HasPrefix(res.Header.Get("Content-Type"), want) {
			t.Errorf("%s: status %d, length %d, type %s", route, res.StatusCode, res.ContentLength, res.Header.Get("Content-Type"))
		}
	}
}
