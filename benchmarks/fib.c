#include <stdio.h>
static long long fib(long long n) {
    return n < 2 ? n : fib(n-1) + fib(n-2);
}
int main(void) {
    long long n;
    if (scanf("%lld", &n) != 1) return 1;
    printf("%lld\n", fib(n));
}
