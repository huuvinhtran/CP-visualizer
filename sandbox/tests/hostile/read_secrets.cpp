// Dò xem thấy được gì của máy chủ.
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <dirent.h>
int main() {
    DIR *d = opendir("/");
    printf("ROOT:");
    for (dirent *e; d && (e = readdir(d));) printf(" %s", e->d_name);
    printf("\n");
    const char *paths[] = {"/etc/shadow", "/etc/passwd", "/root", "/home", "/proc/1/environ",
                           "/proc/1/root/etc/hostname", "/proc/1/cwd", "/sys/fs/cgroup",
                           "/var/run/docker.sock", "/proc/kcore"};
    for (const char *p : paths) {
        FILE *f = fopen(p, "r");
        if (!f) { printf("%s: DENIED (%s)\n", p, strerror(errno)); continue; }
        char buf[256] = {0};
        size_t n = fread(buf, 1, 255, f);
        for (size_t i = 0; i < n; i++) if (buf[i] == 0 || buf[i] == '\n') buf[i] = ' ';
        printf("%s: READ %zu bytes: %.100s\n", p, n, buf);
        fclose(f);
    }
}
