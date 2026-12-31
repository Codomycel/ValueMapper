using System.Globalization;

// Usage: dotnet run --project ValueMapper/Examples            (check)
//        dotnet run --project ValueMapper/Examples -- update  (rewrite the expected output)
CultureInfo.DefaultThreadCurrentCulture = CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;

var update = args.Length == 1 && args[0] == "update";
var expected = Path.Combine(FindProject(), "Expected");
var failures = 0;
var console = Console.Out;

foreach (var type in typeof(Program).Assembly.GetTypes().Where(t => t.Name == "Example").OrderBy(t => t.Namespace))
{
    var name = type.Namespace!.Split('.')[^1];
    var output = new StringWriter();
    Console.SetOut(output);
    type.GetMethod("Run")!.Invoke(null, null);
    Console.SetOut(console);

    var actual = output.ToString().ReplaceLineEndings("\n");
    var file = Path.Combine(expected, name + ".txt");
    if (update)
        File.WriteAllText(file, actual);
    else if (!File.Exists(file) || File.ReadAllText(file).ReplaceLineEndings("\n") != actual)
    {
        failures++;
        console.WriteLine($"FAILED {name}. Actual output:\n{actual}");
        continue;
    }
    console.WriteLine($"ok {name}");
}

return failures == 0 ? 0 : 1;

static string FindProject()
{
    var directory = new DirectoryInfo(AppContext.BaseDirectory);
    while (directory != null && !File.Exists(Path.Combine(directory.FullName, "Examples.csproj")))
        directory = directory.Parent;
    return directory?.FullName ?? throw new InvalidOperationException("Examples.csproj not found.");
}
