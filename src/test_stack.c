#include <stdint.h>

__attribute__((noinline))
int test_stack(int a, int b)
{
    volatile int x;
    volatile int y;
    volatile int z;

    x = a + 1;
    y = b + 2;
    z = x + y;

    return z;
}