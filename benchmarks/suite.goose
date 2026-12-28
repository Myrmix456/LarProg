import std;
import os;

recursive fn fib(n: i64) -> i64 {
    if n < 2 { return n; }
    return fib(n - 1) + fib(n - 2);
}

fn compute(n: i64) -> i64 {
    var x: i64 = 1;
    for i in n { x = (x * 48271 + 17) % 2147483647; }
    return x;
}

struct Job { n: i64 }
struct Answer { value: i64 }

thread_fn worker() {
    let job = qget<Job>();
    qput(Answer { compute(job.n) });
}

fn array_work(n: i64, sorted: bool) -> i64 {
    var a: i64[>..] = [];
    a.resize(n, 0);
    for i in n { a[i] = (i * 7919 + 31) % 65521; }
    if sorted {
        for i in 1..n {
            let v = a[i];
            var j = i;
            while j > 0 && a[j - 1] > v {
                a[j] = a[j - 1];
                j--;
            }
            a[j] = v;
        }
    }
    var total: i64 = 0;
    for i in n { total += a[(i * 7919) % n] * (i % 97 + 1); }
    return total;
}

fn buffers(n: i64) -> i64 {
    var x: i64 = 0;
    for i in n {
        let size = 256 + i % 31;
        var a: i64[>..] = [];
        a.resize(size, 0);
        for j in size { a[j] = (i + j) % 65521; }
        x += a[x % size];
    }
    return x;
}

fn stream(n: i64, update: bool) -> i64 {
    var a: i64[>..] = [];
    a.resize(n, 0);
    var total: i64 = 0;
    if !update {
        for i in n { a[i] = i + 1; }
    }
    for p in 64 {
        if update {
            for i in n { a[i] += i + p; }
        } else {
            for i in n { total += (a[i] + p) * 3; }
        }
    }
    if update { for i in n { total += a[i]; } }
    return total;
}

fn main() {
    var line: u8[>..] = [];
    assert(read_line(line));
    let code, ok = parse_int(line);
    assert(ok);
    let mode = code % 10;
    let n = code / 10;
    if mode >= 8 { print(stream(n, mode == 8)); return; }
    if mode == 0 { print(fib(n)); return; }
    if mode == 1 { print(compute(n)); return; }
    if mode == 2 || mode == 3 { print(array_work(n, mode == 2)); return; }
    if mode == 4 {
        var s: u8[>..] = [];
        assert(read_line(s));
        var x: i64 = 0;
        for i in n { x = (x * 31 + s[i % s.len]) % 1000000007; }
        print(x);
        return;
    }
    if mode == 5 { print(buffers(n)); return; }
    qput(Job { n });
    qput(Job { n + 1 });
    let a = thread_spawn(worker);
    let b = thread_spawn(worker);
    let left = qget<Answer>();
    let right = qget<Answer>();
    thread_wait(a);
    thread_wait(b);
    print(left.value + right.value);
}
