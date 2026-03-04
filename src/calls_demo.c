#include <stdint.h>

__attribute__((noinline))
int g(int x) {
    // petit calcul simple
    return x * 3 + 1;
}

__attribute__((noinline))
int f(int x) {
    // appel imbriqué -> force la gestion de ra
    int y = g(x + 2);
    return y ^ 0x55;
}

__attribute__((noinline))
int kernel(int in) {
    // plusieurs appels -> augmente la pression
    int a = f(in);
    int b = f(a + 1);
    return a + b;
}