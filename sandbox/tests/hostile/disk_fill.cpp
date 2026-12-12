// Ghi file vào /tmp và /box tới khi lỗi.
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstring>
static long fill(const char *dir) {
    static char buf[1 << 20];
    long mb = 0;
    for (int i = 0; i < 100000; i++) {
        char name[64];
        snprintf(name, sizeof name, "%s/f%d", dir, i);
        FILE *f = fopen(name, "w");
        if (!f) { printf("%s: open failed: %s\n", dir, strerror(errno)); return mb; }
        size_t n = fwrite(buf, 1, sizeof buf, f);
        int closed = fclose(f);
        if (n != sizeof buf || closed != 0) { printf("%s: write failed after %ld MB: %s\n", dir, mb, strerror(errno)); return mb; }
        mb++;
    }
    return mb;
}
static void cleanup(const char *dir) {
    for (int i = 0; i < 100000; i++) {
        char name[64];
        snprintf(name, sizeof name, "%s/f%d", dir, i);
        if (remove(name) != 0) break;
    }
}
int main() {
    signal(SIGXFSZ, SIG_IGN);
    long a = fill("/tmp"), b = fill("/box");
    cleanup("/tmp");
    cleanup("/box");  // chừa chỗ để in kết quả
    printf("tmp=%ldMB box=%ldMB\n", a, b);
}
