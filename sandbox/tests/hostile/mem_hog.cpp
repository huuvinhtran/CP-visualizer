// Xin và chạm vào bộ nhớ từng 64 MiB, tới 8 GiB.
#include <cstdio>
#include <cstdlib>
#include <cstring>
int main() {
    const size_t chunk = 64u << 20;
    size_t total = 0;
    for (int i = 0; i < 128; i++) {
        char *p = (char *)malloc(chunk);
        if (!p) { printf("malloc failed at %zu MB\n", total >> 20); return 3; }
        memset(p, 1, chunk);
        total += chunk;
        printf("%zu MB\n", total >> 20);
        fflush(stdout);
    }
    printf("allocated %zu MB\n", total >> 20);
    return 0;
}
