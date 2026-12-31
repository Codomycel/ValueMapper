#region full
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using ValueMapperUtility;

namespace Examples.WebApi;

public class CreateProductRequest { public string Name { get; set; } = ""; public decimal Price { get; set; } }
public class Product { public int Id { get; set; } public string Name { get; set; } = ""; public decimal Price { get; set; } }
public class ProductResponse { public int Id { get; set; } public string Name { get; set; } = ""; public decimal Price { get; set; } }

public static class ProductEndpoints
{
    // Request model to entity, then entity to response model. No registration is needed.
    public static ProductResponse Create(CreateProductRequest request)
    {
        var product = ValueMapper.Map<CreateProductRequest, Product>(request);
        product.Id = 1; // normally assigned by the database
        return ValueMapper.Map<Product, ProductResponse>(product);
    }

    public static void Register(WebApplication app) =>
        app.MapPost("/products", (CreateProductRequest request) => Results.Ok(Create(request)));
}

public static class Example
{
    public static void Run()
    {
        var response = ProductEndpoints.Create(new CreateProductRequest { Name = "Lamp", Price = 12.50m });

        Console.WriteLine($"{response.Id} {response.Name} {response.Price}");
    }
}
#endregion
