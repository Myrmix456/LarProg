// Fork from a tiny native process so wait4 does not include the Python
// interpreter's resident set in the program's pre-exec high-water mark.
#define _GNU_SOURCE
#include <stdio.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv) {
  struct timespec start, end;
  if (argc != 2 || clock_gettime(CLOCK_MONOTONIC, &start))
    return 125;
  pid_t child = fork();
  if (child < 0)
    return 125;
  if (!child) {
    alarm(60);
    execl(argv[1], argv[1], (char *)NULL);
    _exit(127);
  }
  int status;
  struct rusage usage;
  if (wait4(child, &status, 0, &usage) != child ||
      clock_gettime(CLOCK_MONOTONIC, &end) || !WIFEXITED(status))
    return 125;
  if (WEXITSTATUS(status))
    return WEXITSTATUS(status);
  long ns = (end.tv_sec - start.tv_sec) * 1000000000L + end.tv_nsec - start.tv_nsec;
  long us = (usage.ru_utime.tv_sec + usage.ru_stime.tv_sec) * 1000000L
            + usage.ru_utime.tv_usec + usage.ru_stime.tv_usec;
  fprintf(stderr, "wait4 %ld %ld %ld %ld\n", ns, us, usage.ru_maxrss, usage.ru_minflt);
  return 0;
}
