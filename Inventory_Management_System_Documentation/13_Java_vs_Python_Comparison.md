# 13 — Java vs Python Comparison (for a Java developer)

## Language-level

| Concept | Java | Python (as used in Inventory Management System) |
|---|---|---|
| Variable declaration | `String name = "x";` | `name = "x"` |
| Type safety | Compile-time enforced | Runtime; hints optional (`def f(x: int) -> str`) |
| Null | `null` | `None` |
| Boolean | `boolean`, `true/false` | `bool`, `True/False` |
| Collections | `List`, `Map`, generics `<T>` | `list`, `dict`, `set` — no generics syntax |
| Loops | `for (X x : list)` | `for x in list:` |
| String concat | `+` or `String.format` | `f"text {var}"` (f-strings) |
| Comments | `//`, `/* */` | `#`, `"""docstring"""` |
| Package | `package com.inventory;` | folder + `__init__.py`, `from app.models import X` |
| Build | Maven `pom.xml` → JAR | `pip` + `requirements.txt`, run `.py` directly |
| Exception | `try/catch/finally`, checked vs unchecked | `try/except/finally`, no checked exceptions |
| Interface | `interface` keyword | duck typing — no formal interface needed (Protocol exists but unused here) |
| Annotation | `@Override`, `@Entity` | decorators `@router.get` (execute code, not just metadata) |
| Lambda | `x -> x*2` | `lambda x: x*2` |
| Streams | `list.stream().map()...` | list comprehensions `[x*2 for x in list]` |

## Framework-level: Spring Boot vs FastAPI

| | Spring Boot (Java) | FastAPI (Inventory Management System) |
|---|---|---|
| Entry point | `@SpringBootApplication` + `main()` | `app = FastAPI()` in `main.py` |
| Endpoint | `@RestController` + `@GetMapping("/api/x")` | `@router.get("/api/x")` on a function |
| Request body | `@RequestBody Dto dto` | `payload: PrIn` (Pydantic model auto-parsed) |
| DI | `@Autowired`, constructor injection | `Depends(get_db)` parameter injection |
| Validation | `@Valid` + Bean Validation | Pydantic field types auto-validate (422 on failure) |
| ORM | JPA/Hibernate `@Entity` | SQLAlchemy `DeclarativeBase` classes |
| DB session | `@Transactional` / EntityManager | `Session` from `get_db` dependency, `db.commit()` |
| Auth | Spring Security filters | `HTTPBearer` + `get_current_user` dependency |
| Server | embedded Tomcat | Uvicorn (ASGI) |
| API docs | Springdoc/Swagger | auto `/docs` (OpenAPI) |
| Async | WebFlux / CompletableFuture | `async def` + `await` (Inventory Management System mostly sync `def` — FastAPI threadpools them) |

## Code example — same endpoint in both worlds

**Java/Spring:**
```java
@RestController
public class PrController {
  @PostMapping("/api/prs")
  public Pr create(@RequestBody PrIn in, @AuthenticationPrincipal User user) {
    // validate, save via repository, return
  }
}
```

**Inventory Management System/FastAPI:**
```python
@router.post("/api/prs")
def create_pr(payload: PrIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # validate, save via db.add/commit, return dict
```

Same shape: decorator registers route → typed body → injected dependencies → business logic → return value serialized to JSON.

## JDBC vs SQLAlchemy

- **JDBC** = raw SQL through Java; you write `SELECT * FROM materials WHERE sku=?`.
- **JPA/Hibernate** = ORM, maps entities to tables.
- **SQLAlchemy** = Python ORM, two styles: Core (SQL expressions) and ORM (class-mapped). Inventory Management System uses ORM style:
  ```python
  mat = db.scalar(select(Material).where(Material.sku == sku))
  db.add(mat); db.commit()
  ```
  Like `entityManager.find()` / `repository.save()`.

## Servlet container vs Uvicorn/ASGI

- Java: request → Servlet container (Tomcat) → your servlet → response.
- Python: request → Uvicorn (ASGI server) → FastAPI app → your endpoint function → response.
- ASGI is the async equivalent of the Servlet API — but Python's is natively async.

## Synchronous vs asynchronous

- Java traditional: one thread per request (thread-per-request servlet model).
- FastAPI: supports `async def` for non-blocking I/O, but **Inventory Management System endpoints are mostly plain `def`** — FastAPI automatically runs sync functions in a threadpool so they don't block the event loop. For a DB-heavy ERP this is simpler and perfectly adequate.

## Maven vs pip

- Maven: `pom.xml` declares deps + plugins, `mvn package` → JAR.
- pip: `requirements.txt` declares versions, `pip install -r` → site-packages; run `python -m uvicorn app.main:app`.
- Both pin versions for reproducibility.

## When would you pick which?

- **Java/Spring** — large enterprise shops, strong typing, mature ecosystem, existing Java team.
- **Python/FastAPI** — rapid prototyping, data/analytics-heavy work (pandas!), smaller team, the demand-analysis engine would be much harder in Java.
- Inventory Management System chose Python largely because the analytics pipeline (pandas DataFrames, groupby windows) is far more natural in Python than Java.
