"""Packs ValueMapper and installs it into clean projects.

Checks the package layout and that it holds nothing sensitive; that the generator runs with no
configuration on .NET 6, 8 and 10, beside the SDK's own generators; that runtime-only mode switches
it off; that no dependency or Roslyn assembly reaches the consumer; and that upgrading from the
published release and removing the package both leave a clean build. Nothing is published.

    python tools/verify_package.py
"""
import os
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
var json = JsonSerializer.Serialize(one, Json.Default.Target);
#if NET7_0_OR_GREATER
var digits = Patterns.Digits().IsMatch(json);
#else
var digits = Regex.IsMatch(json, "[0-9]");
#endif
Console.WriteLine($"{one.Value} {many[0].Value}");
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
            check(output.strip() == "5 6", f"{name}: unexpected output {output!r}")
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
        check(output == "5 6", f"{version}: unexpected output {output!r}")
    output = build_and_run('System.Console.WriteLine("removed");', None)
    check(output == "removed", f"after removal: unexpected output {output!r}")


if __name__ == "__main__":
    sys.exit(main())
