use std::io::{self, Read};
use std::thread;

fn fib(n: i64) -> i64 {
    if n < 2 {
        n
    } else {
        fib(n - 1) + fib(n - 2)
    }
}

fn compute(n: i64) -> i64 {
    let mut x = 1i64;
    for _ in 0..n {
        x = (x * 48271 + 17) % 2147483647;
    }
    x
}

fn array_work(n: usize, sort: bool) -> i64 {
    let mut a = vec![0i64; n];
    for i in 0..n {
        a[i] = (i as i64 * 7919 + 31) % 65521;
    }
    if sort {
        for i in 1..n {
            let v = a[i];
            let mut j = i;
            while j > 0 && a[j - 1] > v {
                a[j] = a[j - 1];
                j -= 1;
            }
            a[j] = v;
        }
    }
    let mut total = 0;
    for i in 0..n {
        total += a[(i * 7919) % n] * (i as i64 % 97 + 1);
    }
    total
}

fn buffers(n: i64) -> i64 {
    let mut x = 0i64;
    for i in 0..n {
        let size = (256 + i % 31) as usize;
        let mut a = vec![0i64; size];
        for j in 0..size {
            a[j] = (i + j as i64) % 65521;
        }
        x += a[x as usize % size];
    }
    x
}

fn stream(n: usize, update: bool) -> i64 {
    let mut a = vec![0i64; n];
    let mut total = 0;
    if !update {
        for i in 0..n { a[i] = i as i64 + 1; }
    }
    for pass in 0..64 {
        if update {
            for i in 0..n { a[i] += i as i64 + pass; }
        } else {
            for i in 0..n { total += (a[i] + pass) * 3; }
        }
    }
    if update { a.iter().sum() } else { total }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut parts = input.split_whitespace();
    let code: i64 = parts.next().unwrap().parse().unwrap();
    let n = code / 10;
    let result = match code % 10 {
        0 => fib(n),
        1 => compute(n),
        2 | 3 => array_work(n as usize, code % 10 == 2),
        4 => {
            let s = parts.next().unwrap().as_bytes();
            let mut x = 0i64;
            for i in 0..n as usize {
                x = (x * 31 + s[i % s.len()] as i64) % 1000000007;
            }
            x
        }
        5 => buffers(n),
        8 | 9 => stream(n as usize, code % 10 == 8),
        _ => {
            let a = thread::spawn(move || compute(n));
            let b = thread::spawn(move || compute(n + 1));
            a.join().unwrap() + b.join().unwrap()
        }
    };
    println!("{}", result);
}
