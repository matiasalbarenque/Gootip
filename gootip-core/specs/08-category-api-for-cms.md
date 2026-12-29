# SPEC 08 — Category API for the CMS and storefront

> **Status:** Implemented
> **Depends on:** SPEC 03, SPEC 04, SPEC 05, SPEC 07
> **Date:** 2026-12-28
> **Objective:** Verify and document the Core API for protected category creation and public browsing of the single-level catalog by the CMS and storefront.

## Scope

**In:**

- The Core contract for category creation and list queries, including categories with zero products.
- A verification scenario that creates categories and retrieves them across multiple pages through the existing API.
- Integration examples for `gootip-front-cms` and `gootip-front`, including public pagination, write authorization, and validation errors.

**Out of scope:**

- Category hierarchy and subcategories. Gootip has one category level.
- Category lifecycle, product assignment changes, manual ordering, storefront URLs, and SEO metadata.
- Client implementation in `gootip-front-cms` and `gootip-front`, and deployment.

## Data model

Core generates the UUID in `core.categories`. Use it as the key for CMS rows and product references.

```ts
type CreateCategoryRequest = {
  name: string;
  description?: string | null;
};

type CategoryResponse = {
  id: string;
  name: string;
  description: string | null;
  createdAt: string;
  updatedAt: string;
};

type CategoryListResponse = {
  data: CategoryResponse[];
  meta: { page: number; limit: number; total: number; totalPages: number };
};
```

- Trim `name` and require 1–120 characters. PostgreSQL enforces uniqueness on `lower(name)` across the catalog.
- Trim `description` and limit it to 5,000 characters. Omitted, `null`, and whitespace-only descriptions are stored and returned as `null`.
- Core sets both timestamps and serializes them as ISO 8601 UTC strings. Extra request fields, including `parentId`, return `400`.

## API contract

| Method  | Path                  | Access              | Success                          |
| ------- | --------------------- | ------------------- | -------------------------------- |
| `GET`   | `/api/categories`     | Public              | `200` and a page of categories   |
| `GET`   | `/api/categories/:id` | Public              | `200` and the requested category |
| `POST`  | `/api/categories`     | `editor` or `admin` | `201` and the persisted category |
| `PATCH` | `/api/categories/:id` | `editor` or `admin` | `200` and the updated category   |

- To create a category through API Gateway, send `Authorization: Bearer <access-token>`, `Content-Type: application/json`, and a body such as `{"name":"Home","description":"Home goods"}`. Core uses validated Gateway claims. Protected requests sent directly to the local Nest HTTP server lack that context. Test authorized creation with the existing Lambda integration fixture.
- Creation returns `400` for invalid input, `401` without trusted identity, `403` for a trusted identity without an allowed role, and `409` for a case-insensitive duplicate name. Use the existing Nest error responses.
- List query parameters are `page` (1–10,000, default 1), `limit` (1–100, default 20), and optional `search` (1–120 trimmed characters). Search matches a case-insensitive literal substring of the name. Malformed, repeated, unknown, and out-of-range parameters return `400`.
- Core applies the search, ordering, and page boundaries in PostgreSQL. Rows sort by `name` ascending under the database collation, then by `id` ascending. The matching count is independent of the requested page. `totalPages` is `Math.ceil(total / limit)`.
- An empty result returns `data: []`, `total: 0`, and `totalPages: 0`. A request past the last page returns `data: []` with the requested page and the current matching totals.
- Numbered pages reflect the catalog at request time. Creation or renaming between requests can move categories across page boundaries. Page counts and separate requests provide no snapshot guarantee.

SPEC 04 defines category detail and edit behavior.

## Client usage

- **Storefront (`gootip-front`).** Request `GET /api/categories?page=1&limit=100` without authentication. A catalog of up to 100 categories fits in the first response. If `meta.page < meta.totalPages`, request the next page with the same limit and append its `data`. Stop after the last page or at the supported page limit.
- **CMS (`gootip-front-cms`).** Use the same public list with `page=1&limit=20` as the starting point. Use `meta.total` and `meta.totalPages` for table navigation, and reset to page 1 when `search` changes. Send authenticated create or edit requests through API Gateway.

## Implementation plan

1. In `gootip-core/test/categories.integration.spec.ts`, extend the existing disposable PostgreSQL fixture to create categories through authorized Lambda requests and browse consecutive pages through the public HTTP route. Assert exact metadata and that every fixture UUID appears once for an unchanged catalog. Exercise anonymous requests at the storefront boundary with 100 and 101 categories. Reuse existing coverage for uniqueness, search escaping, malformed input, and permissions.
2. Update the category API section in `gootip-core/README.md` with authenticated creation and anonymous list examples. Show the storefront's `limit=100` request and how to continue when additional pages exist. Show the CMS's numbered table requests with `limit=20`. Explain the direct local HTTP authentication limitation for writes.
3. Run Core formatting, lint, type checking, unit tests, and its existing PostgreSQL integration workflow. Review the documented request and response examples against the integration assertions.

## Acceptance criteria

- [x] An `editor` or `admin` receives `201` with a generated UUID, normalized fields, and UTC timestamps. A subsequent list request can read the same category before any product has been assigned to it.
- [x] An anonymous write receives `401`, a trusted `user` write receives `403`, and an authorized request with a case-insensitive duplicate name receives `409`.
- [x] Invalid names, hierarchical fields, and invalid pagination parameters receive `400`.
- [x] For an unchanged catalog, consecutive bounded page requests return all categories in the specified order with no repeated or missing UUIDs. Each response includes the matching totals, including on a partial last page.
- [x] Anonymous storefront requests with `limit=100` return the entire unchanged catalog when it contains at most 100 categories. With 101 categories, the first page returns 100 records and `totalPages: 2`, and the second page returns the final record.
- [x] Filtered and empty results, and pages beyond the end, return the documented metadata.
- [x] The Core README shows authorized creation and public list examples for both clients, including the storefront request for a second page.

## Decisions and research

- **Single-level taxonomy.** Use clear category names that describe how shoppers would browse the catalog. Shopify shows how grouping related products can support discovery by product type or customer intent. Gootip's single-level model is a product requirement. [Shopify collections](https://help.shopify.com/en/manual/products/collections)
- **Stable identity and display fields.** Use the generated UUID, required name, and optional description. commercetools distinguishes stable identity from display fields and URL slugs. Gootip's case-insensitive name uniqueness is its own catalog rule. [commercetools Categories API guide](https://docs.commercetools.com/learning-implement-product-discovery-and-presentation/category-queries-best-practices/understand-the-categories-api)
- **Bounded numbered pages.** Use `page`, `limit`, and `totalPages` to traverse the catalog and support direct page navigation in the CMS table. Google recommends bounding list requests, and Zalando favors cursors for efficient traversal of changing or large datasets. The API contract documents how concurrent writes affect numbered pages. [Google AIP-158](https://google.aip.dev/158), [Zalando REST API pagination guidelines](https://opensource.zalando.com/restful-api-guidelines/#pagination)
- **Shared public reads and protected writes.** Both clients use the same public list. The CMS uses the `editor` and `admin` permissions for writes. Core owns the API examples and integration tests. When the CMS connects, align its current three-character name minimum with Core's rule of 1–120 characters after trimming.
