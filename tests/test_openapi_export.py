from stacklens import reports


def endpoint(name, url, method="GET", framework="FastAPI"):
    return {
        "kind": "endpoint",
        "name": name,
        "status": "confirmed",
        "path": "api.py",
        "line": 1,
        "meta": {"full": url, "method": method, "framework": framework},
    }


def test_openapi_valid_methods_and_templates():
    result = reports.openapi(
        [
            endpoint("first", "/items/{id}"),
            endpoint("different method", "/items/{id}", "POST"),
            endpoint("conflict", "/items/{name}", "DELETE"),
            endpoint("unsupported", "/bad", "CONNECT"),
            endpoint("duplicate parameter", "/{id}/{id}"),
            endpoint("broken", "/a/{id"),
            endpoint("whitespace", "/a/b c"),
            endpoint("express", "/orders/:order_id", framework="Express"),
        ]
    )
    assert set(result["paths"]) == {"/items/{id}", "/orders/{order_id}"}
    assert set(result["paths"]["/items/{id}"]) == {"get", "post"}
    assert result["paths"]["/orders/{order_id}"]["get"]["parameters"][0]["name"] == "order_id"
    assert result["x-omitted"] == [
        "conflict",
        "unsupported",
        "duplicate parameter",
        "broken",
        "whitespace",
    ]
