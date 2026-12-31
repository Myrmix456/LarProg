#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <pthread.h>
#endif

typedef long long I;

static I fib(I n) {
    return n < 2 ? n : fib(n - 1) + fib(n - 2);
}

static I compute(I n) {
    I x = 1;
    for (I i = 0; i < n; ++i) x = (x * 48271 + 17) % 2147483647;
    return x;
}

static I array_work(I n, int sort) {
    I *a = (I *)calloc(n, sizeof *a);
    if (!a) exit(1);
    for (I i = 0; i < n; ++i) a[i] = (i * 7919 + 31) % 65521;
    if (sort) {
        for (I i = 1; i < n; ++i) {
            I v = a[i], j = i;
            while (j > 0 && a[j - 1] > v) {
                a[j] = a[j - 1];
                --j;
            }
            a[j] = v;
        }
    }
    I total = 0;
    for (I i = 0; i < n; ++i) total += a[(i * 7919) % n] * (i % 97 + 1);
    free(a);
    return total;
}

static I buffers(I n) {
    I x = 0;
    for (I i = 0; i < n; ++i) {
        I size = 256 + i % 31;
        I *a = (I *)calloc(size, sizeof *a);
        if (!a) exit(1);
        for (I j = 0; j < size; ++j) a[j] = (i + j) % 65521;
        x += a[x % size];
        free(a);
    }
    return x;
}

#ifdef _WIN32
static DWORD WINAPI worker(void *p) {
#else
static void *worker(void *p) {
#endif
    I *v = (I *)p;
    *v = compute(*v);
    return 0;
}

static I parallel(I n) {
    I jobs[2] = {n, n + 1};
#ifdef _WIN32
    HANDLE ids[2];
    for (int i = 0; i < 2; ++i) {
        ids[i] = CreateThread(NULL, 0, worker, jobs + i, 0, NULL);
        if (!ids[i]) exit(1);
    }
    if (WaitForMultipleObjects(2, ids, TRUE, INFINITE) != WAIT_OBJECT_0) exit(1);
    for (int i = 0; i < 2; ++i) CloseHandle(ids[i]);
#else
    pthread_t ids[2];
    for (int i = 0; i < 2; ++i)
        if (pthread_create(ids + i, NULL, worker, jobs + i)) exit(1);
    for (int i = 0; i < 2; ++i)
        if (pthread_join(ids[i], NULL)) exit(1);
#endif
    return jobs[0] + jobs[1];
}

int main(void) {
    I code, result = 0;
    if (scanf("%lld", &code) != 1) return 1;
    I n = code / 10;
    switch (code % 10) {
        case 0: result = fib(n); break;
        case 1: result = compute(n); break;
        case 2: case 3: result = array_work(n, code % 10 == 2); break;
        case 4: {
            char s[256];
            if (scanf("%255s", s) != 1) return 1;
            I length = strlen(s);
            for (I i = 0; i < n; ++i) result = (result * 31 + s[i % length]) % 1000000007;
            break;
        }
        case 5: result = buffers(n); break;
        case 6: result = parallel(n); break;
        case 8: case 9: {
            I *a = (I *)calloc(n, sizeof *a);
            if (!a) exit(1);
            int update = code % 10 == 8;
            if (!update) for (I i = 0; i < n; ++i) a[i] = i + 1;
            for (I p = 0; p < 64; ++p) {
                if (update) for (I i = 0; i < n; ++i) a[i] += i + p;
                else for (I i = 0; i < n; ++i) result += (a[i] + p) * 3;
            }
            if (update) for (I i = 0; i < n; ++i) result += a[i];
            free(a);
            break;
        }
    }
    printf("%lld\n", result);
}
