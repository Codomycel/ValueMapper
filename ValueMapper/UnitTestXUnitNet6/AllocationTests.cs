using ValueMapperUtility;

namespace UnitTestXUnitNet6
{
    // The allocation gate (SG-616). Allocated bytes do not depend on the machine's speed, unlike
    // timings, so this can block a merge. Compiled for both engines.
    public class AllocationTests
    {
        public class Source { public int Id { get; set; } public string Name { get; set; } = "n"; public long Amount { get; set; } }
        public class Target { public int Id { get; set; } public string Name { get; set; } = ""; public long Amount { get; set; } }

        public class Child { public int Id { get; set; } }
        public class ChildTarget { public int Id { get; set; } }
        public class Parent { public List<Child> Children { get; set; } = Enumerable.Range(0, 10).Select(_ => new Child()).ToList(); }
        public class ParentTarget { public List<ChildTarget>? Children { get; set; } }
        public class Root { public List<Parent> Parents { get; set; } = Enumerable.Range(0, 100).Select(_ => new Parent()).ToList(); }
        public class RootTarget { public List<ParentTarget>? Parents { get; set; } }

        private const int Calls = 1000;
        private static object? _kept; // stops the allocation being optimised away

        // The smallest of several batches: other tests may clear the caches meanwhile
        private static long PerCall(Func<object> call, int calls = Calls)
        {
            for (var i = 0; i < 100; i++)
                _kept = call();
            var best = long.MaxValue;
            for (var batch = 0; batch < 20; batch++)
            {
                var before = GC.GetAllocatedBytesForCurrentThread();
                for (var i = 0; i < calls; i++)
                    _kept = call();
                best = Math.Min(best, (GC.GetAllocatedBytesForCurrentThread() - before) / calls);
            }
            return best;
        }

        // Remembering the objects of a large graph, so that shared instances stay shared, reuses its
        // tables from one operation to the next (#333)
        [Fact]
        public void WarmGraph_AllocatesNoMoreThanTheResult()
        {
            var source = new Root();

            var expected = PerCall(() => new RootTarget
            {
                Parents = source.Parents.ConvertAll(p => new ParentTarget { Children = p.Children.ConvertAll(c => new ChildTarget { Id = c.Id }) })
            }, 50);

            Assert.InRange(PerCall(() => ValueMapper.Map<Root, RootTarget>(source), 50), 0, expected + 1024);
        }

        [Fact]
        public void WarmCalls_AllocateNoMoreThanTheyNeed()
        {
            var source = new Source();
            var items = Enumerable.Range(0, 100).Select(_ => new Source()).ToArray();

            var one = PerCall(() => new Target { Id = source.Id, Name = source.Name, Amount = source.Amount });
            var list = PerCall(() => items.Select(s => new Target { Id = s.Id, Name = s.Name, Amount = s.Amount }).ToList());
            var array = PerCall(() => Array.ConvertAll(items, s => new Target { Id = s.Id, Name = s.Name, Amount = s.Amount }));

            Assert.Equal(one, PerCall(() => ValueMapper.Map<Source, Target>(source)));
            // A collection call may add a few small objects of its own, whatever the number of items
            Assert.InRange(PerCall(() => ValueMapper.MapList<Source, Target>(items)), 0, list + 256);
            Assert.InRange(PerCall(() => ValueMapper.MapToArray<Source, Target>(items)), 0, array + 256);
        }
    }
}
