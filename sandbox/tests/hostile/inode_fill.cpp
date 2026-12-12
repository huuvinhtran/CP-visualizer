// Tạo file rỗng trong /tmp và /box tới khi lỗi: mỗi inode tốn bộ nhớ kernel.
#include <cerrno>
#include <cstdio>
#include <cstring>
static long fill(const char *dir) {
    for (long i = 0; i < 2000000; i++) {
        char name[64];
        snprintf(name, sizeof name, "%s/i%ld", dir, i);
        FILE *f = fopen(name, "w");
        if (!f) { fprintf(stderr, "%s: %s\n", dir, strerror(errno)); return i; }
        fclose(f);
    }
    return -1;
}
int main() {
    long a = fill("/tmp"), b = fill("/box");
    printf("tmp=%ld box=%ld\n", a, b);
}
