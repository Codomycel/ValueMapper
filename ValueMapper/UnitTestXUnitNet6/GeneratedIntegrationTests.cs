using System.Reflection;
using ValueMapperUtility;
using ValueMapperUtility.CompilerServices;

namespace UnitTestXUnitNet6
{
    // Generated and runtime mappings working together. Each test registers its own pair types.
    public class GeneratedIntegrationTests
    {
        public class Item { public int Value { get; set; } = 1; public bool Fail { get; set; } }
        public class ItemDto { public int Value { get; set; } }
        public class Order { public Item? Head { get; set; } public List<Item> Lines { get; set; } = new(); }
        public class OrderDto
        {
            private ItemDto? _head; // not an auto-property: the pair stays on the first tier
            public ItemDto? Head { get => _head; set => _head = value; }
            public List<ItemDto>? Lines { get; set; }
        }

        private static int _itemCalls;

        private static void RegisterItem() =>
            GeneratedMappings.Register<Item, ItemDto>(source =>
            {
                Interlocked.Increment(ref _itemCalls);
                if (source.Fail)
                    throw new TargetInvocationException(new InvalidOperationException());
                return new ItemDto { Value = source.Value + 100 };
            }, GeneratedMappings.ContractVersion);

        [Fact]
        public void RuntimeGraph_UsesGeneratedChildrenOnceAndKeepsItsRules()
        {
            RegisterItem();
            var shared = new Item();
            var order = new Order { Head = new Item { Fail = true }, Lines = new() { shared, shared } };

            for (var use = 0; use < 40; use++)
            {
                _itemCalls = 0;
                var result = ValueMapper.Map<Order, OrderDto>(order);

                Assert.Null(result.Head);                        // a failing child leaves null
                Assert.Same(result.Lines![0], result.Lines[1]);  // instance reuse
                Assert.Equal(101, result.Lines[0].Value);        // the generated mapping served it
                Assert.Equal(2, _itemCalls);                     // head once, shared line once
            }
        }

        public class Thrower { }
        public class ThrowerDto { }

        [Fact]
        public void AFailingGeneratedMapping_IsNotRunAgainByTheRuntime()
        {
            var calls = 0;
            var after = 0;
            GeneratedMappings.Register<Thrower, ThrowerDto>(
                _ => { calls++; throw new TargetInvocationException(new InvalidOperationException()); },
                GeneratedMappings.ContractVersion);

            Assert.Throws<TargetInvocationException>(() => ValueMapper.Map<Thrower, ThrowerDto>(new Thrower(), (_, _) => after++));
            Assert.False(ValueMapper.TryMap<Thrower, ThrowerDto>(new Thrower(), out _));
            Assert.Equal(2, calls);
            Assert.Equal(0, after);
        }

        public class Wrapped { public int Value { get; set; } = 1; }
        public class WrappedDto { public int Value { get; set; } }

        private static TDst Through<TSrc, TDst>(TSrc source) where TDst : new() => ValueMapper.Map<TSrc, TDst>(source);

        [Fact]
        public void GenericAndReflectionCallers_GetTheRegisteredMapping()
        {
            GeneratedMappings.Register<Wrapped, WrappedDto>(_ => new WrappedDto { Value = 2 }, GeneratedMappings.ContractVersion);

            Assert.Equal(2, Through<Wrapped, WrappedDto>(new Wrapped()).Value);
            var reflected = typeof(GeneratedIntegrationTests)
                .GetMethod(nameof(Through), BindingFlags.NonPublic | BindingFlags.Static)!
                .MakeGenericMethod(typeof(Wrapped), typeof(WrappedDto))
                .Invoke(null, new object[] { new Wrapped() });
            Assert.Equal(2, ((WrappedDto)reflected!).Value);
        }

        public class Raced { public int Value { get; set; } = 1; }
        public class RacedDto { public int Value { get; set; } }

        [Fact]
        public void ConcurrentUseWithRegistrationAndClears_AlwaysMapsCompletely()
        {
            Parallel.For(0, 20_000, new ParallelOptions { MaxDegreeOfParallelism = 8 }, i =>
            {
                if (i == 500)
                    GeneratedMappings.Register<Raced, RacedDto>(s => new RacedDto { Value = s.Value }, GeneratedMappings.ContractVersion);
                if (i % 97 == 0)
                    ValueMapper.Clear<Raced, RacedDto>();
                if (i % 1009 == 0)
                    ValueMapper.ClearCaches();

                var result = (i % 3) switch
                {
                    0 => ValueMapper.Map<Raced, RacedDto>(new Raced()),
                    1 => ValueMapper.MapList<Raced, RacedDto>(new[] { new Raced() })[0],
                    _ => ValueMapper.MapToExisting(new Raced(), new RacedDto())
                };
                Assert.Equal(1, result.Value);
            });
        }
    }
}
