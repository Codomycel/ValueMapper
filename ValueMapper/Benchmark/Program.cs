using BenchmarkDotNet.Running;
using Benchmark.Comparison;

namespace Benchmark
{
    public class Program
    {
        public static int Main(string[] args)
        {
            // Never publish numbers for mappers that do different work.
            Equivalence.VerifyAll();
            Console.WriteLine("Equivalence check passed: all mappers match the manual baseline.");

            if (args.Length == 1 && args[0] == "verify")
                return 0;

            var summaries = BenchmarkSwitcher.FromAssembly(typeof(Program).Assembly)
                .Run(args.Length == 0 ? new[] { "--filter", "*" } : args);

            // BenchmarkDotNet exits 0 even when a benchmark fails; surface failures.
            var failed = summaries.Any(s => s.HasCriticalValidationErrors || s.Reports.Any(r => !r.Success));
            return failed ? 1 : 0;
        }
    }
}
