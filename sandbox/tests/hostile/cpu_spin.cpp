// Vòng lặp vô hạn ăn CPU.
int main() { volatile unsigned long x = 0; for (;;) x++; }
