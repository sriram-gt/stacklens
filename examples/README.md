# Example targets

**Harbor** is a small, original full-stack source fixture. It has a React TypeScript root and order card, a nested FastAPI order route, SQLAlchemy declarations, an Express status route and two Prisma models. It is for static inspection. The sample service returns a constructed value and does not persist orders. Do not install or launch the target as part of analysis.

Analyze examples/harbor from the project root. Expect GET /api/v1/shop/orders/{order_id} and GET /health, SQLAlchemy Customer and Order, Prisma Warehouse and Bin, two foreign-key links and an alias from App.tsx to OrderCard.tsx. External framework imports remain unresolved when their source is absent.

Additional fixtures in tests/fixtures/edge cover a Flask blueprint, a two-file JavaScript cycle, a dynamic import and a malformed Python sample stored as text for the test harness. tests/fixtures/java contains a Spring Boot entry, a Spring MVC route and JPA fields. These samples are separate from the built-in Harbor inventory.
