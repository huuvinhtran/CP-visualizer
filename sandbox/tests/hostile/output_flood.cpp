// In 1 GiB ra stdout.
#include <cstdio>
int main() {
    static char buf[1 << 16];
    for (size_t i = 0; i < sizeof buf; i++) buf[i] = 'A' + i % 26;
    for (long i = 0; i < (1L << 30) / (long)sizeof buf; i++) fwrite(buf, 1, sizeof buf, stdout);
    return 0;
}
