"""Packs ValueMapper and installs it into clean projects.

Checks that the package carries the source generator, that it runs with no configuration, that
runtime-only mode switches it off and that nothing is added as a dependency. Nothing is published.

    python tools/verify_package.py
"""
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "ValueMapper" / "ValueMapperCore" / "ValueMapper.csproj"
VERSION = "0.0.0-verify"

PROGRAM = """using System;
using ValueMapperUtility;

var one = ValueMapper.Map<Source, Target>(new Source { Value = 5 });
var many = ValueMapper.MapList<Source, Target>(new[] { new Source { Value = 6 } });
Console.WriteLine($"{one.Value} {many[0].Value}");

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
        for expected in ("analyzers/dotnet/roslyn4.8/cs/ValueMapper.Generator.dll",
                         "analyzers/dotnet/roslyn4.12/cs/ValueMapper.Generator.dll",
                         "buildTransitive/ValueMapper.props", "lib/net6.0/ValueMapper.dll"):
            check(expected in names, f"{expected} is missing")
        check("<dependency " not in manifest, "the package declares a dependency")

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

            generated = [p.name for p in (consumer / "generated").rglob("*.g.cs")]
            check(any(n.endswith("Initializer.g.cs") for n in generated) == registered,
                  f"{name}: registration expected {registered}, generated {generated}")
            check(any(n.endswith("Interceptor.g.cs") for n in generated) == intercepted,
                  f"{name}: interception expected {intercepted}, generated {generated}")
            print(f"{name}: ok")


if __name__ == "__main__":
    sys.exit(main())
