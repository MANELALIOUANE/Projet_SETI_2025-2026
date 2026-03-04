#include <stdint.h>
typedef int32_t q31;

static q31 x1 = 0, x2 = 0, x3 = 0, x4 = 0;

#define H0 1
#define H1 2
#define H2 3
#define H3 2
#define H4 1

// IMPORTANT: pas static inline, et noinline -> gardé même avec -DLETS_NO_MAIN
__attribute__((noinline))
q31 process_sample(q31 x0)
{
    // calcul en 64-bit pour éviter UB overflow
    int64_t acc =
        (int64_t)x0 * H0 +
        (int64_t)x1 * H1 +
        (int64_t)x2 * H2 +
        (int64_t)x3 * H3 +
        (int64_t)x4 * H4;

    // fenêtre glissante (état persistant)
    x4 = x3;
    x3 = x2;
    x2 = x1;
    x1 = x0;

    return (q31)acc;
}

#ifndef LETS_NO_MAIN
int main(void)
{
    while (1) {
        q31 input_data;
        asm volatile ("mv %0, a0" : "=r"(input_data) :: "memory");

        q31 result = process_sample(input_data);

        asm volatile ("mv a0, %0" :: "r"(result) : "a0", "memory");
    }
}
#endif