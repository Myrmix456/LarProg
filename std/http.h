#ifndef LARSTD_HTTP_H
#define LARSTD_HTTP_H
#include <stdint.h>

int lp_http_validate(const char *method, const char *data, const char *mime);
const char *lp_http_request(const char *method, const char *url, const char *data,
                            const char *mime, int64_t *status);
const char *lp_http_get(const char *url, int64_t *status);
#endif
