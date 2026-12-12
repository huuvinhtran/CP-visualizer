#include <bits/stdc++.h>
using namespace std;
int n, W, w[105], v[105]; long long dp[100005];
int main(){ cin>>n>>W; for(int i=1;i<=n;i++) cin>>w[i]>>v[i];
  for(int i=1;i<=n;i++) for(int j=W;j>=w[i];j--) dp[j]=max(dp[j],dp[j-w[i]]+v[i]);
  cout<<dp[W]; }
