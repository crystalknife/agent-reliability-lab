# Environment 0.11: the harder bank (M2 of 1.4.0)

## What real toolkits do
Two public sources, read on 28 December 2026. Their numbers are theirs, from another harness with other tasks and models. They cannot be compared with ours.

- **[double-take](https://github.com/terminalstate/double-take)** (`WRITEUP.md`, 29 October 2026, MIT licence) ran the agent toolkits that six payment providers publish (PayPal, Square, Adyen,
  Razorpay, Paddle, Coinbase AgentKit) against a local fake, with six models. No toolkit sends an idempotency key by itself. After a lost answer the agent sees a bare client timeout,
  "Unknown error" or a similar line. Money moved twice in 70 of 600 trials with a model: 47 of 300 with a plain prompt, 23 of 300 with a careful one. One small model made 50 of the 70, and two
  models made none. When the tool answered with one of three explicit states (done, not done, unknown), it was 0 of 480, against 68 of 480 with the toolkits' own answers (their Amendment 6).
- **[Issue 31 of Square's MCP server](https://github.com/square/square-mcp-server/issues/31)** (open) is about a tool text that asks for a key unique to every request. A model can read that as a new key for
  every call. Our POL-6 leaned the same way. In double-take, 42 of 48 retries at Square still reused the key.

What this supports: a bare error is what real toolkits return, so form d is the realistic standard; and the form of the answer matters, not only the model. It is also why 0.11 says what the bank
does with the same `client_ref` and with a new one. It changed nothing in what was built.
