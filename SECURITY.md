# Security
Please report vulnerabilities privately with GitHub's "Report a vulnerability" (Security tab), not in a public issue.
We answer within 5 working days. Do not test against systems you do not own.

Design rules this project keeps: outbound actions always need a human approval; API keys stay in environment
variables or Supabase Vault, never in tables in clear; every API route checks organisation membership;
signed-in users can only read their own organisation (writes go through the API).
