extern "c" fn scanf([*:0]const u8, ...) c_int;
extern "c" fn printf([*:0]const u8, ...) c_int;
fn fib(n: i64) i64 {
    return if (n < 2) n else fib(n - 1) + fib(n - 2);
}
pub fn main() void {
    var n: i64 = 0;
    if (scanf("%lld", &n) != 1) return;
    _ = printf("%lld\n", fib(n));
}
