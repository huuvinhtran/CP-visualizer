#include <iostream>
long long counter = 0;
int main() {
    while (true)
        if (++counter == 3000000) break;
    std::cout << counter << std::endl;
}
