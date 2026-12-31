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
