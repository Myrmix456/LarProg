# Network clients and sockets

## HTTP and HTTPS

Use [std.http](http.larp) with a complete URL. The [example client](../examples/http_get.larp) reads one URL from standard input.

```larp
use std.http;

task main() -> i64 {
    match http::get("https://example.com/") {
        Ok(response) {
            show response.status;
            show response.body;
            give 0;
        }
        Err(reason) { show reason; give 1; }
    }
}
```

`http::get(url)` returns `Result[Response, text]`. The response contains an i64 HTTP status code and a UTF-8 body. A 404 or 500 is a valid response. Transport failure, certificate rejection, embedded NUL, malformed UTF-8 or a body larger than 4 MiB returns an error. Empty responses have an empty string body.

The client accepts lowercase `http://` and `https://` schemes, with no embedded credentials. Encode spaces and non-ASCII path data using percent escapes. The URL before the fragment must fit 8,192 bytes. Fragments stay local. Requests are blocking, use direct connections and do not follow redirects. Check the returned status before consuming the body.

Windows uses [WinHTTP](https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopenrequest) and platform certificate validation. DNS and connection timeouts are five seconds each, with fifteen seconds per send or receive. Linux loads `libcurl.so.4` on first use and enables both [certificate](https://curl.se/libcurl/c/CURLOPT_SSL_VERIFYPEER.html) and [hostname verification](https://curl.se/libcurl/c/CURLOPT_SSL_VERIFYHOST.html). Install the libcurl runtime with TLS support and system CA certificates. Linux sets five seconds for connection establishment and fifteen seconds for the whole transfer. Blocking DNS resolvers can delay timeout handling.

The [loopback checks](../tests/integration/web_client.py) cover status handling, query strings, rejected redirects, invalid bodies and the size cap. When the OpenSSL command is available, a temporary self-signed HTTPS endpoint also checks that the client starts TLS and rejects the certificate. No trust store changes are required.

## DNS, TCP and UDP

[std.net](net.larp) supports IPv4, IPv6 and DNS names. Use `"::1"` for the IPv6 loopback address in socket APIs. Use brackets around IPv6 addresses in URLs.

| API | Behavior |
|---|---|
| `resolve(host, family)` | Returns `Address(ip, family)`. Request `4`, `6` or `0` for the first available family. |
| `listen(host, port)`, `connect(host, port)`, `accept(listener)` | Create TCP listeners and streams. A connection tries the resolver's addresses in order. |
| `udp_bind(host, port)` | Opens a datagram socket. Port zero requests an available local port. |
| `local_port(sock)` | Returns the socket's assigned port. |
| `udp_send(sock, host, port, data)` | Sends one UTF-8 datagram, up to 65,507 bytes, and returns its byte count. The destination must match the bound address family. |
| `udp_receive(sock)` | Reads one datagram as UTF-8. An empty datagram is valid. Invalid text and embedded NUL return an error. The sender's address is not included. |
| `close(sock)` | Releases a listener, stream or datagram socket. Subsequent use of that handle fails. |

Socket operations block without timeouts. Close every socket on all exit paths. TCP preserves byte order but has no message boundaries. UDP preserves message boundaries but delivery and ordering are not guaranteed. The [UDP example](../examples/udp.larp) sends a packet to a local socket. The [TCP example](../examples/network.larp) runs a server and client in one process.
