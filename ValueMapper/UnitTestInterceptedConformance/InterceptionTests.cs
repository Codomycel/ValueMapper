using System.Linq.Expressions;
using System.Reflection;
using ValueMapperUtility;

namespace UnitTestInterceptedConformance
{
    public class InterceptionTests
    {
        public class Source { public int Value { get; set; } = 7; }
        public class Target { public int Value { get; set; } }
        public class ThrowingTarget
        {
            public ThrowingTarget() => throw new InvalidOperationException("constructor");
            public int Value { get; set; }
        }

        public class Leaf { public int Value { get; set; } }
        public class LeafDto { public int Value { get; set; } }
        public class Branch { public Leaf? Leaf { get; set; } = new(); public Leaf? Same { get; set; } = new(); }
        public class BranchDto { public LeafDto? Leaf { get; set; } = new(); public Leaf? Same { get; set; } = new(); }
        public class Trunk { public Branch? Branch { get; set; } = new(); }
        public class TrunkDto { public BranchDto? Branch { get; set; } = new(); }

        private static TrunkDto Nested(Trunk source) => ValueMapper.Map<Trunk, TrunkDto>(source);

        [Fact]
        public void NestedCall_IsInterceptedAndDeepCopies()
        {
            Assert.Contains(Calls(nameof(Nested)), m => m.DeclaringType!.Namespace == "ValueMapperUtility.Generated");

            var source = new Trunk();
            source.Branch!.Leaf!.Value = 3;
            source.Branch.Same!.Value = 4;
            var result = Nested(source);
            Assert.Equal(3, result.Branch!.Leaf!.Value);
            Assert.Equal(4, result.Branch.Same!.Value);
            Assert.NotSame(source.Branch.Same, result.Branch.Same);

            source.Branch.Leaf = null;
            Assert.Null(Nested(source).Branch!.Leaf);
            source.Branch = null;
            Assert.Null(Nested(source).Branch);
        }

        // Two levels differ in type; the identical Leaf copy does not count
        [Theory]
        [InlineData(0, false, false)]
        [InlineData(1, true, false)]
        [InlineData(2, true, true)]
        public void NestedCall_HonoursTheDepthLimit(int limit, bool branch, bool leaf)
        {
            var previous = ValueMapper.MaxMappingDepth;
            ValueMapper.MaxMappingDepth = limit;
            try
            {
                var result = Nested(new Trunk());
                Assert.Equal(branch, result.Branch != null);
                Assert.Equal(leaf, result.Branch?.Leaf != null);
                if (branch)
                    Assert.NotNull(result.Branch!.Same);
                Assert.Equal(branch, ValueMapper.MapList<Trunk, TrunkDto>(new[] { new Trunk() })[0].Branch != null);
            }
            finally
            {
                ValueMapper.MaxMappingDepth = previous;
            }
        }

        public class Bag
        {
            public List<string>? Names { get; set; } = new() { "a" };
            public int[]? Numbers { get; set; } = { 1, 2 };
            public List<int>? Widened { get; set; } = new() { 3 };
            public Dictionary<string, int>? Counts { get; set; } = new() { ["a"] = 1 };
            public string[]? Listed { get; set; } = { "x" };
        }

        public class BagDto
        {
            public List<string>? Names { get; set; } = new();
            public int[]? Numbers { get; set; }
            public List<long>? Widened { get; set; }
            public Dictionary<string, int>? Counts { get; set; }
            public List<string>? Listed { get; set; }
        }

        private class Failing : List<int>, IEnumerable<int>
        {
            IEnumerator<int> IEnumerable<int>.GetEnumerator() => throw new InvalidOperationException();
        }

        private static BagDto Copy(Bag source) => ValueMapper.Map<Bag, BagDto>(source);

        // An ignored set that ignores nothing forces the runtime, which is the reference
        private static BagDto ByRuntime(Bag source) => ValueMapper.Map<Bag, BagDto>(source, new HashSet<string> { "none" });

        [Fact]
        public void Collections_AreCopiedAsByTheRuntime()
        {
            Assert.Contains(Calls(nameof(Copy)), m => m.DeclaringType!.Namespace == "ValueMapperUtility.Generated");

            var empty = new Bag { Names = null, Numbers = null, Widened = null, Counts = null, Listed = null };
            var failing = new Bag { Widened = new Failing() };
            foreach (var source in new[] { new Bag(), empty, failing })
            {
                var expected = ByRuntime(source);
                foreach (var actual in new[] { Copy(source), ValueMapper.MapList<Bag, BagDto>(new[] { source })[0] })
                {
                    Assert.Equal(expected.Names, actual.Names);
                    Assert.Equal(expected.Numbers, actual.Numbers);
                    Assert.Equal(expected.Widened, actual.Widened);
                    Assert.Equal(expected.Counts, actual.Counts);
                    Assert.Equal(expected.Listed, actual.Listed);
                }
            }

            var bag = new Bag();
            var copy = Copy(bag);
            Assert.NotSame(bag.Names, copy.Names);
            Assert.NotSame(bag.Numbers, copy.Numbers);
            Assert.NotSame(bag.Counts, copy.Counts);
        }

        private static Target Direct(Source source) => ValueMapper.Map<Source, Target>(source);

        private static Target Ignoring(Source source, ISet<string>? ignored)
            => ValueMapper.Map<Source, Target>(source, ignoredProperties: ignored);

        // The methods a method calls, read from its IL
        private static IEnumerable<MethodBase> Calls(string name)
        {
            var method = typeof(InterceptionTests).GetMethod(name, BindingFlags.NonPublic | BindingFlags.Static)!;
            var il = method.GetMethodBody()!.GetILAsByteArray()!;
            for (var i = 0; i + 4 < il.Length; i++)
            {
                if (il[i] != 0x28) // call
                    continue;
                MethodBase? called = null;
                try { called = method.Module.ResolveMethod(BitConverter.ToInt32(il, i + 1)); }
                catch (ArgumentException) { }
                if (called != null)
                    yield return called;
            }
        }

        [Theory]
        [InlineData(nameof(Direct))]
        [InlineData(nameof(Ignoring))]
        public void MapCall_IsIntercepted(string caller)
            => Assert.Equal("ValueMapperUtility.Generated", Assert.Single(Calls(caller)).DeclaringType!.Namespace);

        [Fact]
        public void InterceptedCall_MapsAndKeepsTheRuntimeRules()
        {
            Assert.Equal(7, Direct(new Source()).Value);
            Assert.Equal("source", Assert.Throws<ArgumentNullException>(() => Direct(null!)).ParamName);
            Assert.Equal(7, Ignoring(new Source(), null).Value);
            Assert.Equal(7, Ignoring(new Source(), new HashSet<string>()).Value);
            Assert.Equal(0, Ignoring(new Source(), new HashSet<string> { "Value" }).Value);
        }

        [Fact]
        public void ThrowingConstructor_IsWrappedAsByTheRuntime()
        {
            var error = Assert.Throws<TargetInvocationException>(() => ValueMapper.Map<Source, ThrowingTarget>(new Source()));
            Assert.IsType<InvalidOperationException>(error.InnerException);
        }

        [Fact]
        public void ExpressionTree_KeepsThePublicMethod()
        {
            Expression<Func<Source, Target>> expression = s => ValueMapper.Map<Source, Target>(s, null);
            Assert.Equal(typeof(ValueMapper), ((MethodCallExpression)expression.Body).Method.DeclaringType);
        }
    }
}
