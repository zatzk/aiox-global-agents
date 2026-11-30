# When to Mock

Mock at **system boundaries** only:

- External APIs (payment, email, etc.)
- Databases (sometimes - prefer test DB)
- Time/randomness
- File system (sometimes)

Don't mock:

- Your own classes/modules
- Internal collaborators
- Anything you control

## Designing for Mockability

At system boundaries, design interfaces that are easy to mock:

**1. Use dependency injection**

Pass external dependencies in rather than creating them internally:

```typescript
// Easy to mock
function processPayment(order, paymentClient) {
  return paymentClient.charge(order.total);
}

// Hard to mock
function processPayment(order) {
  const client = new StripeClient(process.env.STRIPE_KEY);
  return client.charge(order.total);
}
```

**2. Prefer SDK-style interfaces over generic fetchers**

Create specific functions for each external operation instead of one generic function with conditional logic:

```typescript
// GOOD: Each function is independently mockable
const api = {
  getUser: (id) => fetch(`/users/${id}`),
  getOrders: (userId) => fetch(`/users/${userId}/orders`),
  createOrder: (data) => fetch('/orders', { method: 'POST', body: data }),
};

// BAD: Mocking requires conditional logic inside the mock
const api = {
  fetch: (endpoint, options) => fetch(endpoint, options),
};
```

The SDK approach means:
- Each mock returns one specific shape
- No conditional logic in test setup
- Easier to see which endpoints a test exercises
- Type safety per endpoint

## Anchor Boundary Integration Tests to Real Contracts & Traffic

AI-authored mocks at system boundaries fail when the model hallucinates how a database, queue, or external API behaves. Prefer real contracts over hand-invented stubs:

1. **Real Containerized Dependencies (`Testcontainers`):** Use ephemeral real instances (`@testcontainers/mongodb`, `@testcontainers/postgresql`, `@testcontainers/minio`, Redis containers) for persistence, migrations, and queue boundaries rather than mocking ORMs/drivers.
2. **Contract-Derived Verification (`Pact` / OpenAPI / Zod):** For HTTP/async service boundaries, derive boundary stubs and verification tests from actual OpenAPI, GraphQL, or **Pact** consumer-driven contracts (`tests/contracts/`) instead of guessing response payloads.
3. **Shadow Traffic / Golden Snapshots (Refactors & Migrations):** When refactoring critical services or migrating stacks, record anonymized real staging/production requests and replay them against both legacy and new code paths, diffing outputs against golden snapshots rather than trusting synthetic unit mocks.
