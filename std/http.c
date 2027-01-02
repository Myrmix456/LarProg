#include "../compiler/include/utf8.h"
#include <stdint.h>
#include <stdlib.h>
#include "budget.h"
#include <string.h>
#include "http.h"

// lp_concat copies into the calling thread's text region.
const char *lp_concat(const char *, const char *);

enum { MAX_BODY = 4 * 1024 * 1024, MAX_URL = 8192 };
typedef struct {
  const char *method, *data;
  size_t size;
  char header[sizeof("Content-Type: ") + 255];
} Request;

// Keep request framing under the control of the HTTP backend. A media
// type is one field value, never a list of caller-provided header lines.
int lp_http_validate(const char *method, const char *data, const char *mime) {
  if (!strcmp(method, "GET"))
    return *data || *mime ? -5 : 0;
  if (strcmp(method, "POST") && strcmp(method, "PUT") &&
      strcmp(method, "PATCH") && strcmp(method, "DELETE"))
    return -5;
  if (strlen(data) > MAX_BODY)
    return -3;
  if (!*mime && !*data && !strcmp(method, "DELETE"))
    return 0;
  if (strlen(mime) > 255)
    return -6;
  const char *tokens = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!#$%&'*+-.^_`|~";
  size_t type = strspn(mime, tokens);
  if (!type || mime[type] != '/')
    return -6;
  const char *sub = mime + type + 1;
  size_t subtype = strspn(sub, tokens);
  if (!subtype || (sub[subtype] && sub[subtype] != ';'))
    return -6;
  for (const unsigned char *p = (const unsigned char *)mime; *p; ++p)
    if (*p < 32 || *p > 126)
      return -6;
  return 0;
}

typedef struct {
  char *data;
  size_t size, capacity;
  int error;
} Body;

static size_t append(char *chunk, size_t width, size_t count, void *context) {
  Body *body = context;
  if (!width || !count)
    return 0;
  if (count > (MAX_BODY - body->size) / width) {
    body->error = -3;
    return 0;
  }
  size_t bytes = count * width;
  if (memchr(chunk, 0, bytes)) {
    body->error = -4;
    return 0;
  }
  if (body->size + bytes > body->capacity) {
    size_t cap = body->capacity ? body->capacity : 8192;
    while (cap < body->size + bytes)
      cap *= 2;
    char *data = lp_realloc(body->data, cap + 1);
    if (!data)
      return 0;
    body->data = data;
    body->capacity = cap;
  }
  memcpy(body->data + body->size, chunk, bytes);
  body->size += bytes;
  body->data[body->size] = 0;
  return bytes;
}

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winhttp.h>

static int fetch(const char *url, const Request *send, Body *body) {
  wchar_t wide[MAX_URL + 1], host[256], path[MAX_URL + 2];
  wchar_t method[8], header[sizeof send->header];
  if (!MultiByteToWideChar(CP_UTF8, 0, send->method, -1, method, 8) ||
      !MultiByteToWideChar(CP_UTF8, 0, send->header, -1, header, sizeof send->header))
    return -1;
  if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, url, -1, wide, MAX_URL + 1))
    return -1;
  URL_COMPONENTS parts = {0};
  parts.dwStructSize = sizeof parts;
  parts.lpszHostName = host;
  parts.dwHostNameLength = 256;
  parts.dwUrlPathLength = parts.dwExtraInfoLength = (DWORD)-1;
  if (!WinHttpCrackUrl(wide, 0, 0, &parts) || !parts.dwHostNameLength ||
      !parts.nPort || (parts.nScheme != INTERNET_SCHEME_HTTP &&
                       parts.nScheme != INTERNET_SCHEME_HTTPS))
    return -1;
  size_t n = parts.dwUrlPathLength;
  if (n)
    memcpy(path, parts.lpszUrlPath, n * sizeof(wchar_t));
  else
    path[n++] = L'/';
  if (parts.dwExtraInfoLength) {
    memcpy(path + n, parts.lpszExtraInfo, parts.dwExtraInfoLength * sizeof(wchar_t));
    n += parts.dwExtraInfoLength;
  }
  path[n] = 0;
  HINTERNET session = WinHttpOpen(L"LarProg/1", WINHTTP_ACCESS_TYPE_NO_PROXY,
                                  NULL, NULL, 0);
  if (!session)
    return -2;
  HINTERNET connection = NULL, request = NULL;
  int code = 0;
  DWORD flags = parts.nScheme == INTERNET_SCHEME_HTTPS ? WINHTTP_FLAG_SECURE : 0;
  DWORD disable = WINHTTP_DISABLE_REDIRECTS | WINHTTP_DISABLE_COOKIES |
                  WINHTTP_DISABLE_AUTHENTICATION;
  DWORD status = 0, size = sizeof status;
  DWORD length = 0;
  int has_length = 0;
  if (!WinHttpSetTimeouts(session, 5000, 5000, 15000, 15000))
    goto done;
  connection = WinHttpConnect(session, host, parts.nPort, 0);
  if (!connection)
    goto done;
  request = WinHttpOpenRequest(connection, method, path, NULL, NULL, NULL, flags);
  if (!request ||
      !WinHttpSetOption(request, WINHTTP_OPTION_DISABLE_FEATURE, &disable, sizeof disable) ||
      !WinHttpSendRequest(request, *header ? header : NULL, (DWORD)wcslen(header),
                          send->size ? (void *)send->data : NULL,
                          (DWORD)send->size, (DWORD)send->size, 0) ||
      !WinHttpReceiveResponse(request, NULL) ||
      !WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                           NULL, &status, &size, NULL))
    goto done;
  // An early socket close can look like EOF to WinHttpReadData. A 304
  // advertises the representation length even though it has no body.
  if (status != 304 && status != 204) {
    size = sizeof length;
    has_length = WinHttpQueryHeaders(request, WINHTTP_QUERY_CONTENT_LENGTH |
                                      WINHTTP_QUERY_FLAG_NUMBER, NULL, &length, &size, NULL);
    if (!has_length && GetLastError() != ERROR_WINHTTP_HEADER_NOT_FOUND)
      goto done;
  }
  for (;;) {
    char chunk[8192];
    DWORD bytes = 0;
    if (!WinHttpReadData(request, chunk, sizeof chunk, &bytes))
      goto done;
    if (!bytes)
      break;
    if (!append(chunk, 1, bytes, body))
      goto done;
  }
  if (!has_length || length == body->size)
    code = (int)status;
done:
  if (request) WinHttpCloseHandle(request);
  if (connection) WinHttpCloseHandle(connection);
  WinHttpCloseHandle(session);
  return code;
}
#else
#include <dlfcn.h>
#include <pthread.h>

// Stable public libcurl.so.4 ABI. Load it only on first use so cross
// builds do not need a libcurl SDK or a target-specific import library.
enum {
  WRITE_DATA = 10001, URL_OPTION = 10002, PROXY = 10004, WRITE_CALLBACK = 20011,
  POST_FIELDS = 10015, POST_SIZE = 60, HEADERS = 10023, METHOD = 10036,
  TIMEOUT = 13, USER_AGENT = 10018, VERIFY_PEER = 64, CONNECT_TIMEOUT = 78,
  VERIFY_HOST = 81, NO_SIGNAL = 99, PROTOCOLS = 181, RESPONSE_CODE = 0x200002
};
static pthread_once_t once = PTHREAD_ONCE_INIT;
static struct {
  int (*global_init)(long);
  void *(*init)(void);
  int (*set)(void *, int, ...);
  int (*perform)(void *);
  int (*info)(void *, int, ...);
  void (*cleanup)(void *);
  void *(*list_append)(void *, const char *);
  void (*list_free)(void *);
  int ready;
} api;

static void load_curl(void) {
  void *lib = dlopen("libcurl.so.4", RTLD_NOW | RTLD_LOCAL);
  if (!lib) return;
  api.global_init = dlsym(lib, "curl_global_init");
  api.init = dlsym(lib, "curl_easy_init");
  api.set = dlsym(lib, "curl_easy_setopt");
  api.perform = dlsym(lib, "curl_easy_perform");
  api.info = dlsym(lib, "curl_easy_getinfo");
  api.cleanup = dlsym(lib, "curl_easy_cleanup");
  api.list_append = dlsym(lib, "curl_slist_append");
  api.list_free = dlsym(lib, "curl_slist_free_all");
  if (api.global_init && api.init && api.set && api.perform && api.info &&
      api.cleanup && api.list_append && api.list_free && !api.global_init(3L))
    api.ready = 1;
  else
    dlclose(lib);
}

static int fetch(const char *url, const Request *send, Body *body) {
  if (pthread_once(&once, load_curl) || !api.ready)
    return -2;
  void *easy = api.init();
  if (!easy)
    return -2;
  long status = 0;
  void *headers = NULL;
  int setup_error = 0;
  if (*send->header) {
    headers = api.list_append(NULL, send->header);
    setup_error = !headers || !api.list_append(headers, "Expect:") ||
        api.set(easy, HEADERS, headers) || api.set(easy, POST_SIZE, (long)send->size) ||
        api.set(easy, POST_FIELDS, send->data);
  }
  // CURLPROTO_HTTP | CURLPROTO_HTTPS. Never follow redirects implicitly.
  int failed = setup_error || api.set(easy, METHOD, send->method) ||
      api.set(easy, URL_OPTION, url) || api.set(easy, PROTOCOLS, 3L) ||
      api.set(easy, PROXY, "") || api.set(easy, USER_AGENT, "LarProg/1") ||
      api.set(easy, VERIFY_PEER, 1L) || api.set(easy, VERIFY_HOST, 2L) ||
      api.set(easy, CONNECT_TIMEOUT, 5L) || api.set(easy, TIMEOUT, 15L) ||
      api.set(easy, NO_SIGNAL, 1L) || api.set(easy, WRITE_CALLBACK, append) ||
      api.set(easy, WRITE_DATA, body) || api.perform(easy) ||
      api.info(easy, RESPONSE_CODE, &status);
  api.cleanup(easy);
  api.list_free(headers);
  return failed ? 0 : (int)status;
}
#endif

// Reject an empty host, credentials, unbracketed IPv6 and invalid ports
// before the platform URL parser has a chance to reinterpret them.
static int valid_authority(const char *host, size_t n) {
  if (!n || memchr(host, '@', n))
    return 0;
  size_t end = 0;
  if (*host == '[') {
    const char *close = memchr(host, ']', n);
    if (!close || !memchr(host, ':', (size_t)(close - host)))
      return 0;
    end = (size_t)(close - host) + 1;
  } else {
    while (end < n && host[end] != ':') {
      if (host[end] == '[' || host[end] == ']')
        return 0;
      ++end;
    }
    if (!end)
      return 0;
  }
  if (end == n)
    return 1;
  if (host[end++] != ':')
    return 0;
  unsigned port = 0;
  for (; end < n; ++end) {
    if (host[end] < '0' || host[end] > '9')
      return 0;
    port = port * 10 + (unsigned)(host[end] - '0');
    if (port > 65535)
      return 0;
  }
  return port != 0;
}

const char *lp_http_request(const char *method, const char *url, const char *data,
                            const char *mime, int64_t *status) {
  *status = lp_http_validate(method, data, mime);
  if (*status)
    return "";
  *status = -1;
  const char *host;
  if (!strncmp(url, "http://", 7)) host = url + 7;
  else if (!strncmp(url, "https://", 8)) host = url + 8;
  else return "";
  size_t authority = strcspn(host, "/?#");
  if (!valid_authority(host, authority))
    return "";
  size_t length = strcspn(url, "#");
  if (length > MAX_URL)
    return "";
  char address[MAX_URL + 1];
  for (size_t i = 0; i < length; ++i) {
    unsigned char c = (unsigned char)url[i];
    if (c <= 32 || c == 127 || c == '\\')
      return "";
    address[i] = (char)c;
  }
  address[length] = 0;
  Body body = {0};
  Request send = {method, data, strlen(data), ""};
  if (*mime) {
    const char prefix[] = "Content-Type: ";
    memcpy(send.header, prefix, sizeof prefix - 1);
    memcpy(send.header + sizeof prefix - 1, mime, strlen(mime) + 1);
  }
  int code = fetch(address, &send, &body);
  *status = body.error ? body.error : code;
  const char *result = "";
  if (*status >= 100 && body.size) {
    const char *p = body.data;
    while (*p && decode_utf8(&p) >= 0) {}
    if (*p)
      *status = -4;
    else
      result = lp_concat(body.data, "");
  }
  lp_free(body.data);
  return result;
}

const char *lp_http_get(const char *url, int64_t *status) {
  return lp_http_request("GET", url, "", "", status);
}
