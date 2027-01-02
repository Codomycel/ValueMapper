"""Packs ValueMapper and installs it into clean projects.

Checks the package layout and that it holds nothing sensitive; that the generator runs with no
configuration on .NET 6, 8 and 10, beside the SDK's own generators; that runtime-only mode switches
it off; that no dependency or Roslyn assembly reaches the consumer; and that upgrading from the
published release and removing the package both leave a clean build. It also runs the documentation
examples against the package with and without generation, an application of several projects, and
incremental builds after member changes. It publishes a trimmed application, and a native AOT one
where the platform linker is installed, and runs them. Nothing is published to a
feed.

The support matrix (design/generator-architecture.md) is checked for each listed SDK that is
installed; --all-sdks fails if one is missing.

    python tools/verify_package.py [--all-sdks]
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "ValueMapper" / "ValueMapperCore" / "ValueMapper.csproj"
PUBLISHED = "1.3.0"
VERSION = "1.3.1-verify"  # above the published release, so that moving to it is an upgrade

LAYOUT = {
    "analyzers/dotnet/roslyn4.8/cs/ValueMapper.Generator.dll",
    "analyzers/dotnet/roslyn4.12/cs/ValueMapper.Generator.dll",
    "buildTransitive/ValueMapper.props",
    "lib/net6.0/ValueMapper.dll",
    "lib/net6.0/ValueMapper.xml",
    "README.md",
}

# The JSON and regex generators ship with the SDK; ValueMapper's has to load beside them
PROGRAM = """using System;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;
using ValueMapperUtility;

var one = ValueMapper.Map<Source, Target>(new Source { Value = 5 });
var many = ValueMapper.MapList<Source, Target>(new[] { new Source { Value = 6 } });
// Generated mappings compile nothing, so they must not load the expression library
var compiles = Array.Exists(AppDomain.CurrentDomain.GetAssemblies(), a => a.GetName().Name == "System.Linq.Expressions");
var json = JsonSerializer.Serialize(one, Json.Default.Target);
#if NET7_0_OR_GREATER
var digits = Patterns.Digits().IsMatch(json);
#else
var digits = Regex.IsMatch(json, "[0-9]");
#endif
Console.WriteLine($"{one.Value} {many[0].Value} {compiles}");
if (!digits) throw new InvalidOperationException(json);

[JsonSerializable(typeof(Target))]
public partial class Json : JsonSerializerContext { }

#if NET7_0_OR_GREATER
public static partial class Patterns
{
    [GeneratedRegex("[0-9]")]
    public static partial Regex Digits();
}
#endif

public class Source { public int Value { get; set; } }
public class Target { public int Value { get; set; } }
"""

CONSUMER = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>{framework}</TargetFramework>
    <EmitCompilerGeneratedFiles>true</EmitCompilerGeneratedFiles>
    <CompilerGeneratedFilesOutputPath>generated</CompilerGeneratedFilesOutputPath>
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="ValueMapper" Version="{version}" />
  </ItemGroup>
</Project>
"""

# name: (target framework, extra arguments, expects registration, expects interception)
CONSUMERS = {
    "default": ("net8.0", [], True, True),
    "runtime-only": ("net8.0", ["-p:ValueMapperGeneration=false"], False, False),
    "net6": ("net6.0", [], True, False),  # C# 10 has no interceptors
    "net10": ("net10.0", [], True, True),
}


# The support matrix: SDK prefix: (target framework, expects registration, expects interception)
SDKS = {
    "6.0.": ("net6.0", False, False),  # compiler too old for the generator
    "7.0.": ("net6.0", False, False),
    "8.0.1": ("net8.0", True, False),  # the oldest compiler that generates
    "9.0.1": ("net8.0", True, True),
    "10.0.": ("net10.0", True, True),
}


# Languages that stay on the runtime path: extension: (extra project property, source)
LANGUAGES = {
    "cs": ("<LangVersion>8.0</LangVersion>", """using ValueMapperUtility;
public class Source { public int Value { get; set; } }
public class Target { public int Value { get; set; } }
public static class Program
{
    public static void Main() => System.Console.WriteLine(ValueMapper.Map<Source, Target>(new Source { Value = 5 }).Value);
}
"""),
    "vb": ("", """Imports ValueMapperUtility
Public Class Source
    Public Property Value As Integer
End Class
Public Class Target
    Public Property Value As Integer
End Class
Module Program
    Sub Main()
        System.Console.WriteLine(ValueMapper.Map(Of Source, Target)(New Source With {.Value = 5}).Value)
    End Sub
End Module
"""),
    "fs": ("", """open ValueMapperUtility
type Source() =
    member val Value = 0 with get, set
type Target() =
    member val Value = 0 with get, set
printfn "%d" (ValueMapper.Map<Source, Target>(Source(Value = 5)).Value)
"""),
}


def run(arguments, directory, environment=None):
    result = subprocess.run(arguments, cwd=directory, env=environment, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"{' '.join(map(str, arguments))} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout


def check(condition, message):
    if not condition:
        raise SystemExit("Package verification failed: " + message)


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        work = Path(temporary)
        feed = work / "feed"
        # pack does not build a project that has GeneratePackageOnBuild, so it would pack whatever is in bin/
        run(["dotnet", "build", PROJECT, "-c", "Release", f"-p:PackageVersion={VERSION}"], ROOT)
        run(["dotnet", "pack", PROJECT, "-c", "Release", f"-p:PackageVersion={VERSION}", "-o", feed], ROOT)

        with zipfile.ZipFile(feed / f"ValueMapper.{VERSION}.nupkg") as package:
            names = package.namelist()
            manifest = package.read("ValueMapper.nuspec").decode("utf-8-sig")
        # NuGet's own bookkeeping entries aside
        content = {n for n in names if n != "[Content_Types].xml" and not n.endswith(".nuspec")
                   and not n.startswith(("_rels/", "package/"))}
        check(content == LAYOUT, f"unexpected layout: missing {LAYOUT - content}, extra {content - LAYOUT}")
        run([sys.executable, ROOT / "tools" / "security_scan.py", "--packages", feed], ROOT)
        check("<dependency " not in manifest, "the package declares a dependency")
        # Nothing that ships, symbols included, may name the folder it was built in
        roots = [form.encode(encoding) for form in {str(ROOT), ROOT.as_posix()} for encoding in ("utf-8", "utf-16-le")]
        for archive in feed.glob("*nupkg"):
            with zipfile.ZipFile(archive) as package:
                leaking = [n for n in package.namelist() if any(root in package.read(n) for root in roots)]
            check(not leaking, f"{archive.name}: the build folder appears in {leaking}")

        # nuget.org only for .NET reference packs; this version of ValueMapper exists in the local feed alone
        (work / "nuget.config").write_text(
            '<configuration><packageSources><clear />'
            f'<add key="local" value="{feed}" />'
            '<add key="nuget.org" value="https://api.nuget.org/v3/index.json" />'
            '</packageSources></configuration>', encoding="utf-8")

        # An empty package cache, so that no other build of this version can be picked up
        environment = dict(os.environ, NUGET_PACKAGES=str(work / "packages"), DOTNET_CLI_USE_MSBUILD_SERVER="0")
        for name, (framework, arguments, registered, intercepted) in CONSUMERS.items():
            consumer = work / name
            consumer.mkdir()
            (consumer / "Program.cs").write_text(PROGRAM, encoding="utf-8")
            (consumer / "Consumer.csproj").write_text(
                CONSUMER.format(framework=framework, version=VERSION), encoding="utf-8")
            run(["dotnet", "restore"] + arguments, consumer, environment)
            run(["dotnet", "build", "-c", "Release", "--no-restore", "-p:UseSharedCompilation=false"] + arguments,
                consumer, environment)
            output = run(["dotnet", consumer / "bin" / "Release" / framework / "Consumer.dll"], consumer,
                         dict(environment, DOTNET_ROLL_FORWARD="Major"))
            expected = "5 6 " + ("False" if registered else "True")
            check(output.strip() == expected, f"{name}: expected {expected!r}, got {output!r}")
            binaries = consumer / "bin" / "Release" / framework
            roslyn = [p.name for p in binaries.rglob("*.dll") if "CodeAnalysis" in p.name or "Generator" in p.name]
            manifest = (binaries / "Consumer.deps.json").read_text(encoding="utf-8")
            check(not roslyn and "Microsoft.CodeAnalysis" not in manifest and "ValueMapper.Generator" not in manifest,
                  f"{name}: compiler assemblies reached the output: {roslyn}")

            generated = [p.name for p in (consumer / "generated").rglob("*.g.cs")]
            check(any(n.endswith("Initializer.g.cs") for n in generated) == registered,
                  f"{name}: registration expected {registered}, generated {generated}")
            check(any(n.endswith("Interceptor.g.cs") for n in generated) == intercepted,
                  f"{name}: interception expected {intercepted}, generated {generated}")
            # Interceptors name call sites; neither they nor the assembly may name this machine's folders
            texts = [f.read_text(encoding="utf-8-sig") for f in (consumer / "generated").rglob("*.cs")]
            check(not any(str(work) in t or str(work).replace("\\", "/") in t for t in texts),
                  f"{name}: a generated file holds an absolute path")
            print(f"{name}: ok")

        upgrade_and_remove(work, environment)
        print("upgrade and removal: ok")
        examples(work, environment)
        print("examples: ok")
        several_projects(work, environment)
        print("several projects: ok")
        incremental_builds(work, environment)
        print("incremental builds: ok")
        trimmed_and_aot(work, environment)
        support_matrix(work, environment, "--all-sdks" in sys.argv)


def upgrade_and_remove(work, environment):
    consumer = work / "upgrade"
    consumer.mkdir()
    project = consumer / "Consumer.csproj"

    def build_and_run(source, version):
        (consumer / "Program.cs").write_text(source, encoding="utf-8")
        text = CONSUMER.format(framework="net8.0", version=version or VERSION)
        if version is None:
            text = text.replace(f'<PackageReference Include="ValueMapper" Version="{VERSION}" />', "")
        project.write_text(text, encoding="utf-8")
        # Emitted by the previous build; left in place they would be compiled a second time
        shutil.rmtree(consumer / "generated", ignore_errors=True)
        run(["dotnet", "build", "-c", "Release", "-p:UseSharedCompilation=false"], consumer, environment)
        return run(["dotnet", consumer / "bin" / "Release" / "net8.0" / "Consumer.dll"], consumer,
                   dict(environment, DOTNET_ROLL_FORWARD="Major")).strip()

    for version in (PUBLISHED, VERSION):
        output = build_and_run(PROGRAM, version)
        # 1.3.0 compiles, so only the mapped values are compared across versions
        check(output.rsplit(" ", 1)[0] == "5 6", f"{version}: unexpected output {output!r}")
    output = build_and_run('System.Console.WriteLine("removed");', None)
    check(output == "removed", f"after removal: unexpected output {output!r}")


def project(directory, files, framework="net8.0", executable=False, references=(), package=True, extra=""):
    """Writes a project that treats warnings as errors; returns its folder."""
    directory.mkdir(parents=True, exist_ok=True)
    items = "".join(f'<ProjectReference Include="../{r}/{r}.csproj" />' for r in references)
    if package:
        items += f'<PackageReference Include="ValueMapper" Version="{VERSION}" />'
    targets = "TargetFrameworks" if ";" in framework else "TargetFramework"
    output = "<OutputType>Exe</OutputType>" if executable else ""
    (directory / f"{directory.name}.csproj").write_text(
        f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>{output}<{targets}>{framework}</{targets}>'
        "<ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable>"
        "<EmitCompilerGeneratedFiles>true</EmitCompilerGeneratedFiles>"
        "<CompilerGeneratedFilesOutputPath>obj/emitted</CompilerGeneratedFilesOutputPath>"
        f"<TreatWarningsAsErrors>true</TreatWarningsAsErrors></PropertyGroup>{extra}<ItemGroup>{items}</ItemGroup></Project>",
        encoding="utf-8")
    for name, text in files.items():
        (directory / name).write_text(text, encoding="utf-8")
    return directory


def build_and_output(directory, environment, framework="net8.0", arguments=()):
    run(["dotnet", "build", "-c", "Release", "-p:UseSharedCompilation=false", *arguments], directory, environment)
    return run(["dotnet", directory / "bin" / "Release" / framework / f"{directory.name}.dll"], directory,
               dict(environment, DOTNET_ROLL_FORWARD="Major")).strip()


def generates(directory):
    return any((directory / "obj" / "emitted").rglob("*.Initializer.g.cs"))


def examples(work, environment):
    """The documentation examples as a package consumer: same output with and without generation."""
    source = ROOT / "ValueMapper" / "Examples"
    outputs = []
    for name, arguments in (("generated", []), ("plain", ["-p:ValueMapperGeneration=false"])):
        directory = project(work / f"examples-{name}" / "Examples", {}, executable=True,
                            extra='<ItemGroup><FrameworkReference Include="Microsoft.AspNetCore.App" /></ItemGroup>')
        for file in source.glob("*.cs"):
            shutil.copy(file, directory)
        shutil.copytree(source / "Expected", directory / "Expected")
        outputs.append(build_and_output(directory, environment, arguments=arguments))
        check(generates(directory) == (name == "generated"), f"examples-{name}: generation did not match the mode")
    check(outputs[0] == outputs[1], f"examples differ with generation:\n{outputs[0]}\n---\n{outputs[1]}")


SHARED = """using System.Runtime.CompilerServices;
[assembly: InternalsVisibleTo("First")]
[assembly: InternalsVisibleTo("Second")]
namespace Shared
{
    public class Source { public int Value { get; set; } }
    public class Target { public int Value { get; set; } }
    internal class Hidden { public int Value { get; set; } }
    internal class HiddenTarget { public int Value { get; set; } }
}
"""

# Both libraries map the same pairs, so each registers them
LIBRARY = """using Shared;
using ValueMapperUtility;
namespace {name};
public static class Maps
{
    public static string Run()
    {
        var source = new Source { Value = 3 };
        return $"{ValueMapper.Map<Source, Target>(source).Value} "
            + $"{ValueMapper.Map<Hidden, HiddenTarget>(new Hidden { Value = 4 }).Value} "
            + $"{ValueMapper.MapList<Source, Target>(new[] { source })[0].Value}";
    }
}
"""

APPLICATION = """if (args.Length > 0)
    System.Console.WriteLine(Second.Maps.Run() + "," + First.Maps.Run());
else
    System.Console.WriteLine(First.Maps.Run() + "," + Second.Maps.Run());
"""


def several_projects(work, environment):
    """Internal types, InternalsVisibleTo, a shared library, transitive references and multi-targeting."""
    root = work / "solution"
    project(root / "Shared", {"Types.cs": SHARED}, framework="net6.0", package=False)
    for name, framework in (("First", "net6.0;net8.0"), ("Second", "net6.0")):
        project(root / name, {"Maps.cs": LIBRARY.replace("{name}", name)}, framework=framework,
                references=["Shared"])
    # The package reaches the application only through the libraries
    for framework in ("net6.0", "net8.0"):
        application = project(root / f"App{framework[3]}", {"Program.cs": APPLICATION}, framework=framework,
                              executable=True, references=["First", "Second"], package=False)
        output = build_and_output(application, environment, framework)
        reverse = run(["dotnet", application / "bin" / "Release" / framework / f"{application.name}.dll", "reverse"],
                      application, dict(environment, DOTNET_ROLL_FORWARD="Major")).strip()
        check(output == reverse == "3 4 3,3 4 3", f"several projects on {framework}: {output!r} {reverse!r}")
    for name in ("First", "Second"):
        check(generates(root / name), f"several projects: nothing was generated in {name}")


def incremental_builds(work, environment):
    """Member changes, in the application and in a referenced library, reach the next build."""
    root = work / "incremental"
    library = project(root / "Library", {}, package=False)
    application = project(root / "Application", {"Program.cs": """using ValueMapperUtility;
var target = ValueMapper.Map<Source, Target>(new Source());
System.Console.WriteLine(string.Join(" ", typeof(Target).GetProperties().OrderBy(p => p.Name)
    .Select(p => $"{p.Name}={p.GetValue(target)}")));
"""}, executable=True, references=["Library"])

    def step(label, source, target, expected):
        (library / "Source.cs").write_text("public class Source {" + source + "}", encoding="utf-8")
        (application / "Target.cs").write_text("public class Target {" + target + "}", encoding="utf-8")
        output = build_and_output(application, environment)
        check(output == expected, f"incremental build after {label}: {output!r}, expected {expected!r}")
        check(generates(application), f"incremental build after {label}: nothing was generated")

    a, b = "public int A { get; set; } = 1;", "public int B { get; set; } = 2;"
    plain_a, plain_b = "public int A { get; set; }", "public int B { get; set; }"
    step("the first build", a, plain_a, "A=1")
    step("adding a member", a + b, plain_a + plain_b, "A=1 B=2")
    step("renaming one", a + "public int C { get; set; } = 3;", plain_a + "public int C { get; set; }", "A=1 C=3")
    step("retyping one", a.replace("int", "long") + b, plain_a.replace("int", "long") + plain_b, "A=1 B=2")
    step("deleting one", a, plain_a, "A=1")
    # Only the referenced library changes
    step("a library change", "public int A { get; set; } = 5;", plain_a, "A=5")


TRIMMED = """using ValueMapperUtility;
var source = new Source { Value = 5, Number = "7" };
Try("map", () => ValueMapper.Map<Source, Target>(source).Value);
Try("converted", () => ValueMapper.Map<Source, Converted>(source).Value + ValueMapper.Map<Source, Converted>(source).Number);
Try("list", () => ValueMapper.MapList<Source, Target>(new[] { source })[0].Value);
Try("create", () => ValueMapper.Create<Source, Built>(source).Value);
Try("create at run time", () => ValueMapper.Create<Source, Widened>(source).Value);

static void Try(string name, System.Func<object> run)
{
    try { System.Console.WriteLine($"{name}={run()}"); }
    catch (System.Exception e) { System.Console.WriteLine($"{name}={e.GetType().Name}"); }
}

public class Source { public int Value { get; set; } public string Number { get; set; } = ""; }
public class Target { public int Value { get; set; } }
public class Converted { public long Value { get; set; } public int Number { get; set; } }
public record Built(int Value);
public record Widened(long Value);
"""


def trimmed_and_aot(work, environment):
    """Records what works after trimming. Not a support claim: the publish reports trim warnings."""
    system = {"win32": "win", "darwin": "osx"}.get(sys.platform, "linux")
    modes = {"trimmed": ["-p:PublishTrimmed=true", "--self-contained"], "aot": ["-p:PublishAot=true"]}
    for mode, arguments in modes.items():
        directory = project(work / mode / "Application", {"Program.cs": TRIMMED}, executable=True)
        file = directory / "Application.csproj"
        file.write_text(file.read_text(encoding="utf-8").replace("<TreatWarningsAsErrors>true", "<TreatWarningsAsErrors>false"),
                        encoding="utf-8")
        try:
            log = run(["dotnet", "publish", "-c", "Release", "-r", f"{system}-x64", "-o", "out",
                       "-p:UseSharedCompilation=false", *arguments], directory, environment)
        except SystemExit as failure:
            if mode != "aot" or "Platform linker not found" not in str(failure):
                raise
            print("aot: not run, the platform linker is not installed")
            continue
        executable = directory / "out" / ("Application.exe" if system == "win" else "Application")
        output = run([executable], directory, environment).splitlines()
        codes = sorted(set(re.findall(r"warning (IL\d+)", log)))
        print(f"{mode}: {' '.join(output)}; warnings {', '.join(codes) or 'none'}")
        # What must keep working. The last call is planned at run time, which needs what trimming removes,
        # and lists do not work under native AOT
        expected = {"map=5", "converted=12", "create=5"} | ({"list=5"} if mode == "trimmed" else set())
        check(expected <= set(output), f"{mode}: {output}, expected {sorted(expected)}")


def support_matrix(work, environment, require_all):
    """Each SDK builds the same consumer with warnings as errors and gets the documented path."""
    installed = [line.split()[0] for line in run(["dotnet", "--list-sdks"], work, environment).splitlines()]
    for prefix, (framework, registered, intercepted) in SDKS.items():
        version = next((v for v in installed if v.startswith(prefix)), None)
        if version is None:
            check(not require_all, f"SDK {prefix}x is not installed")
            print(f"SDK {prefix}x: not installed, not verified")
            continue
        directory = work / f"sdk-{version}"
        directory.mkdir()
        (directory / "global.json").write_text(
            f'{{"sdk": {{"version": "{version}", "rollForward": "disable"}}}}', encoding="utf-8")
        (directory / "Program.cs").write_text(PROGRAM, encoding="utf-8")
        (directory / "Consumer.csproj").write_text(
            CONSUMER.format(framework=framework, version=VERSION), encoding="utf-8")
        run(["dotnet", "build", "-c", "Release", "-p:UseSharedCompilation=false"], directory, environment)
        output = run(["dotnet", directory / "bin" / "Release" / framework / "Consumer.dll"], directory,
                     dict(environment, DOTNET_ROLL_FORWARD="Major")).strip()
        generated = [p.name for p in (directory / "generated").rglob("*.g.cs")]
        paths = (any(n.endswith("Initializer.g.cs") for n in generated),
                 any(n.endswith("Interceptor.g.cs") for n in generated))
        check(output == ("5 6 False" if registered else "5 6 True") and paths == (registered, intercepted),
              f"SDK {version}: output {output!r}, registration and interception {paths}, expected "
              f"{(registered, intercepted)}")
        print(f"SDK {version}: ok")

    for language, (extra, source) in LANGUAGES.items():
        directory = work / f"language-{language}"
        directory.mkdir()
        (directory / f"Program.{language}").write_text(source, encoding="utf-8")
        compile_items = '<ItemGroup><Compile Include="Program.fs" /></ItemGroup>' if language == "fs" else ""
        (directory / f"Consumer.{language}proj").write_text(
            CONSUMER.format(framework="net8.0", version=VERSION)
            .replace("</PropertyGroup>", f"{extra}</PropertyGroup>{compile_items}"), encoding="utf-8")
        run(["dotnet", "build", "-c", "Release", "-p:UseSharedCompilation=false"], directory, environment)
        output = run(["dotnet", directory / "bin" / "Release" / "net8.0" / "Consumer.dll"], directory,
                     dict(environment, DOTNET_ROLL_FORWARD="Major")).strip()
        generated = any((directory / "generated").rglob("*.Initializer.g.cs"))
        check(output == "5" and not generated, f"{language}: output {output!r}, generated {generated}")
        print(f"{'C# 8' if language == 'cs' else language.upper()}: ok")


if __name__ == "__main__":
    sys.exit(main())
