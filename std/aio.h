#ifndef LARSTD_AIO_H
#define LARSTD_AIO_H
#include <stdint.h>
#include <stdio.h>

// Internal interfaces. A read lease pins the socket and excludes other readers.
FILE *lp_open_file(const char *path, int64_t mode);
void *lp_net_reader(int64_t id);
int lp_net_poll_byte(void *reader, int timeout_ms);
void lp_net_release_reader(void *reader);
#endif
