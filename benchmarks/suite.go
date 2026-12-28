package main

import "fmt"

func fib(n int64) int64 {
	if n < 2 {
		return n
	}
	return fib(n-1) + fib(n-2)
}

func compute(n int64) int64 {
	x := int64(1)
	for i := int64(0); i < n; i++ {
		x = (x*48271 + 17) % 2147483647
	}
	return x
}

func arrayWork(n int64, sort bool) int64 {
	a := make([]int64, n)
	for i := int64(0); i < n; i++ {
		a[i] = (i*7919 + 31) % 65521
	}
	if sort {
		for i := int64(1); i < n; i++ {
			v, j := a[i], i
			for j > 0 && a[j-1] > v {
				a[j] = a[j-1]
				j--
			}
			a[j] = v
		}
	}
	total := int64(0)
	for i := int64(0); i < n; i++ {
		total += a[(i*7919)%n] * (i%97 + 1)
	}
	return total
}

func buffers(n int64) int64 {
	x := int64(0)
	for i := int64(0); i < n; i++ {
		size := 256 + i%31
		a := make([]int64, size)
		for j := int64(0); j < size; j++ {
			a[j] = (i + j) % 65521
		}
		x += a[x%size]
	}
	return x
}

func main() {
	var code, result int64
	fmt.Scan(&code)
	n := code / 10
	switch code % 10 {
	case 0:
		result = fib(n)
	case 1:
		result = compute(n)
	case 2, 3:
		result = arrayWork(n, code%10 == 2)
	case 4:
		var s string
		fmt.Scan(&s)
		for i := int64(0); i < n; i++ {
			result = (result*31 + int64(s[i%int64(len(s))])) % 1000000007
		}
	case 5:
		result = buffers(n)
	case 8, 9:
		a := make([]int64, n)
		update := code%10 == 8
		if !update {
			for i := range a {
				a[i] = int64(i) + 1
			}
		}
		for p := int64(0); p < 64; p++ {
			if update {
				for i := range a {
					a[i] += int64(i) + p
				}
			} else {
				for _, v := range a {
					result += (v + p) * 3
				}
			}
		}
		if update {
			for _, v := range a {
				result += v
			}
		}
	case 6:
		ch := make(chan int64, 2)
		go func() { ch <- compute(n) }()
		go func() { ch <- compute(n + 1) }()
		result = <-ch + <-ch
	}
	fmt.Println(result)
}
