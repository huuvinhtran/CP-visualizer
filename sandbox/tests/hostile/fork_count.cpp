// Đếm xem fork được bao nhiêu tiến trình, rồi thoát (con vẫn treo lại).
#include <cstdio>
#include <unistd.h>
int main() {
    int ok = 0, fail = 0;
    for (int i = 0; i < 2000; i++) {
        pid_t p = fork();
        if (p == 0) { for (;;) pause(); }
        if (p > 0) ok++; else fail++;
    }
    printf("forked=%d failed=%d\n", ok, fail);
    return 0;
}
