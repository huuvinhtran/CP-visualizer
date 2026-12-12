#include <bits/stdc++.h>
using namespace std;
const int MOD=1e9+7; bool composite[1000001];
long long power(long long a,long long b){ long long r=1; a%=MOD; while(b){ if(b&1) r=r*a%MOD; a=a*a%MOD; b>>=1;} return r; }
int main(){ for(int i=2;i*i<=1000000;i++) if(!composite[i]) for(int j=i*i;j<=1000000;j+=i) composite[j]=true;
  long long x; cin>>x; cout<<power(x, MOD-2)<<" "<<!composite[x]; }
