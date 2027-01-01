using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class ItemSource { public int Id { get; set; } public string Name { get; set; } = ""; }
    public class ItemTarget { public int Id { get; set; } public string Name { get; set; } = ""; }
    public class BuyerSource { public int Id { get; set; } }
    public class BuyerTarget { public int Id { get; set; } }

    public class BasketSource
    {
        public BuyerSource? Buyer { get; set; }
        public List<ItemSource>? Items { get; set; }
        public int Total { get; set; }
    }

    public class BasketTarget
    {
        public BuyerTarget? Buyer { get; set; }
        public List<ItemTarget>? Items { get; set; }
        public int Total { get; set; }
    }

    public class Fragile { public int Id { get; set; } }

    public class FragileTarget
    {
        public static bool Fail;
        public FragileTarget() { if (Fail) throw new InvalidOperationException("no"); }
        public int Id { get; set; }
    }

    public class CrateSource { public List<Fragile>? Items { get; set; } public int Total { get; set; } }
    public class CrateTarget { public List<FragileTarget>? Items { get; set; } public int Total { get; set; } }

    public class Shelf { public List<BasketSource> Baskets { get; set; } = new(); }
    public class ShelfTarget { public List<BasketTarget> Baskets { get; set; } = new(); }

    public class ItemList : List<ItemSource> { }

    // Lists of objects: the generated mapping must behave as the runtime one, which a call with
    // an ignored set uses
    public class ElementListTests
    {
        private static BasketTarget Map(BasketSource source) => ValueMapper.Map<BasketSource, BasketTarget>(source);

        [Theory]
        [InlineData(typeof(BasketSource), typeof(BasketTarget))]
        [InlineData(typeof(CrateSource), typeof(CrateTarget))]
        public void PairsWithObjectLists_AreRegistered(Type source, Type destination)
        {
            typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.CompilerServices.GeneratedMappings")!
                .GetMethod("RunDeferred", BindingFlags.NonPublic | BindingFlags.Static)!.Invoke(null, null);
            var registration = typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(source, destination);

            Assert.NotNull(registration.GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null));
            Assert.Equal(true, registration.GetField("Elements", BindingFlags.Public | BindingFlags.Static)!.GetValue(null));
        }

        [Theory]
        [InlineData(3)]
        [InlineData(40)] // repeats are found by dictionary in long lists
        public void RepeatedAndNullElements_BehaveAsOnTheRuntime(int count)
        {
            var shared = new ItemSource { Id = 1, Name = "one" };
            var items = Enumerable.Range(0, count).Select(i => new ItemSource { Id = i }).ToList();
            items.Insert(0, shared);
            items.Add(null!);
            items.Add(shared);
            var source = new BasketSource { Buyer = new BuyerSource { Id = 7 }, Items = items, Total = 5 };

            var result = Map(source);

            Assert.Equal(7, result.Buyer!.Id);
            Assert.Equal(5, result.Total);
            Assert.Equal(count + 3, result.Items!.Count);
            Assert.Same(result.Items[0], result.Items[count + 2]);
            Assert.Null(result.Items[count + 1]);
            Assert.Equal("one", result.Items[0].Name);
            Assert.NotSame(result.Items[0], Map(source).Items![0]);
        }

        [Fact]
        public void MissingListsAndSubclasses_BehaveAsOnTheRuntime()
        {
            Assert.Empty(Map(new BasketSource()).Items!);

            var item = new ItemSource { Id = 2 };
            var result = Map(new BasketSource { Items = new ItemList { item, item } });
            Assert.Equal(2, result.Items!.Count);
            Assert.Same(result.Items[0], result.Items[1]);
        }

        [Fact]
        public void AFailingElementConstructor_LeavesTheListUnsetAndTheRestMapped()
        {
            var source = new CrateSource { Items = new() { new Fragile() }, Total = 4 };
            FragileTarget.Fail = true;
            try
            {
                var result = ValueMapper.Map<CrateSource, CrateTarget>(source);
                Assert.Null(result.Items);
                Assert.Equal(4, result.Total);
            }
            finally
            {
                FragileTarget.Fail = false;
            }

            // The depth counters were restored
            Assert.Single(ValueMapper.Map<CrateSource, CrateTarget>(source).Items!);
        }

        [Fact]
        public void TheDepthLimit_AppliesToElements()
        {
            var source = new BasketSource { Items = new() { new ItemSource() } };
            var limit = ValueMapper.MaxMappingDepth;
            try
            {
                ValueMapper.MaxMappingDepth = 0;
                Assert.Null(Assert.Single(Map(source).Items!));
            }
            finally
            {
                ValueMapper.MaxMappingDepth = limit;
            }
        }

        // Inside another tracked mapping, instances are shared across the whole graph
        [Fact]
        public void WithinAnotherMapping_ElementsAreSharedAcrossObjects()
        {
            var item = new ItemSource { Id = 3 };
            var shelf = new Shelf
            {
                Baskets = new() { new() { Items = new() { item } }, new() { Items = new() { item } } }
            };

            var result = ValueMapper.Map<Shelf, ShelfTarget>(shelf);

            Assert.Same(result.Baskets[0].Items![0], result.Baskets[1].Items![0]);
        }
    }
}
