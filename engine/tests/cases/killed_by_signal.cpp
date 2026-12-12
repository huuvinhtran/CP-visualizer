#include <csignal>
#include <iostream>
using namespace std;

int main() {
    int x = 1;
    raise(SIGKILL);  // như khi OOM killer giết chương trình
    cout << x << endl;
}
