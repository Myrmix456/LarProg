const std = @import("std");

extern "c" fn scanf([*:0]const u8, ...) c_int;
extern "c" fn printf([*:0]const u8, ...) c_int;
extern "c" fn calloc(usize, usize) ?*anyopaque;
extern "c" fn free(*anyopaque) void;

fn fib(n: i64) i64 {
    return if (n < 2) n else fib(n - 1) + fib(n - 2);
}

fn compute(n: usize) i64 {
    var x: i64 = 1;
    for (0..n) |_| x = @rem(x * 48271 + 17, 2147483647);
    return x;
}

fn worker(n: usize, result: *i64) void {
    result.* = compute(n);
}

fn arrayWork(n: usize, sort: bool) i64 {
    const ptr = calloc(n, @sizeOf(i64)) orelse @panic("allocation failed");
    defer free(ptr);
    const a: [*]i64 = @ptrCast(@alignCast(ptr));
    for (0..n) |i| a[i] = @intCast((i * 7919 + 31) % 65521);
    if (sort) {
        for (1..n) |i| {
            const v = a[i];
            var j = i;
            while (j > 0 and a[j - 1] > v) : (j -= 1) a[j] = a[j - 1];
            a[j] = v;
        }
    }
    var total: i64 = 0;
    for (0..n) |i| total += a[(i * 7919) % n] * @as(i64, @intCast(i % 97 + 1));
    return total;
}

fn buffers(n: usize) i64 {
    var x: i64 = 0;
    for (0..n) |i| {
        const size = 256 + i % 31;
        const ptr = calloc(size, @sizeOf(i64)) orelse @panic("allocation failed");
        defer free(ptr);
        const a: [*]i64 = @ptrCast(@alignCast(ptr));
        for (0..size) |j| a[j] = @intCast((i + j) % 65521);
        x += a[@as(usize, @intCast(x)) % size];
    }
    return x;
}

pub fn main() !void {
    var code: i64 = 0;
    if (scanf("%lld", &code) != 1) return error.Input;
    const n: usize = @intCast(@divTrunc(code, 10));
    const result: i64 = switch (@rem(code, 10)) {
        0 => fib(@intCast(n)),
        1 => compute(n),
        2, 3 => arrayWork(n, @rem(code, 10) == 2),
        4 => blk: {
            var s: [256]u8 = undefined;
            if (scanf("%255s", &s) != 1) return error.Input;
            const size = std.mem.indexOfScalar(u8, &s, 0).?;
            var x: i64 = 0;
            for (0..n) |i| x = @rem(x * 31 + s[i % size], 1000000007);
            break :blk x;
        },
        5 => buffers(n),
        8, 9 => blk: {
            const ptr = calloc(n, @sizeOf(i64)) orelse @panic("allocation failed");
            defer free(ptr);
            const a: [*]i64 = @ptrCast(@alignCast(ptr));
            const update = @rem(code, 10) == 8;
            var total: i64 = 0;
            if (!update) {
                for (0..n) |i| a[i] = @intCast(i + 1);
            }
            for (0..64) |p| {
                if (update) {
                    for (0..n) |i| a[i] += @intCast(i + p);
                } else {
                    for (0..n) |i| total += (a[i] + @as(i64, @intCast(p))) * 3;
                }
            }
            if (update) {
                for (0..n) |i| total += a[i];
            }
            break :blk total;
        },
        else => blk: {
            var left: i64 = undefined;
            var right: i64 = undefined;
            const a = try std.Thread.spawn(.{}, worker, .{ n, &left });
            const b = try std.Thread.spawn(.{}, worker, .{ n + 1, &right });
            a.join();
            b.join();
            break :blk left + right;
        },
    };
    _ = printf("%lld\n", result);
}
