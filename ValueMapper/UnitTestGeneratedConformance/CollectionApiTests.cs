using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public class Row { public int Id { get; set; } }
    public class RowDto { public int Id { get; set; } }

    public class Watched { public int Id { get; set; } }
    public class WatchedDto
    {
        internal static readonly System.Collections.Concurrent.ConcurrentBag<int> Threads = new();
        public WatchedDto() => Threads.Add(Environment.CurrentManagedThreadId);
        public int Id { get; set; }
    }

    // The collection APIs keep their contract when the pair is generated
    public class CollectionApiTests
    {
        // Around both thresholds of the parallel loop
        [Theory]
        [InlineData(0)]
        [InlineData(199)]
        [InlineData(200)]
        [InlineData(1499)]
        [InlineData(1500)]
        public void ListAndArrayCalls_KeepOrderAndCount(int count)
        {
            var rows = Enumerable.Range(0, count).Select(i => new Row { Id = i }).ToArray();
            var ids = rows.Select(r => r.Id).ToArray();
            var after = new List<int>();

            Assert.Equal(ids, ValueMapper.MapList<Row, RowDto>(rows).Select(r => r.Id));
            Assert.Equal(ids, ValueMapper.MapToArray<Row, RowDto>(rows).Select(r => r.Id));
            Assert.Equal(ids, ValueMapper.MapList<Row, RowDto>(rows, (s, d) => after.Add(d.Id)).Select(r => r.Id));
            Assert.Equal(ids, after);
            Assert.True(IsGenerated<Row, RowDto>());
        }

        [Theory]
        [InlineData(5)]
        [InlineData(300)]
        [InlineData(2000)]
        public void ANullItem_FailsAsOnTheRuntime(int count)
        {
            var rows = Enumerable.Range(0, count).Select(i => new Row { Id = i }).ToArray();
            rows[count - 2] = null!;

            var list = Record.Exception(() => ValueMapper.MapList<Row, RowDto>(rows));
            var array = Record.Exception(() => ValueMapper.MapToArray<Row, RowDto>(rows));

            Assert.Equal(Record.Exception(() => ValueMapper.MapList<Row, RowDto>(rows, new HashSet<string>()))?.Message,
                list?.Message);
            Assert.Equal(Record.Exception(() => ValueMapper.MapToArray<Row, RowDto>(rows, new HashSet<string>()))?.Message,
                array?.Message);
        }

        // A constructor of the caller's can tell which thread it runs on
        [Fact]
        public void BelowTheThreshold_UserCodeStaysOnTheCallingThread()
        {
            var items = Enumerable.Range(0, 199).Select(i => new Watched { Id = i }).ToArray();
            WatchedDto.Threads.Clear();

            ValueMapper.MapList<Watched, WatchedDto>(items);

            Assert.Equal(199, WatchedDto.Threads.Count);
            Assert.All(WatchedDto.Threads, id => Assert.Equal(Environment.CurrentManagedThreadId, id));
            Assert.True(IsGenerated<Watched, WatchedDto>());
        }


        private static bool IsGenerated<TSource, TDestination>()
        {
            typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.CompilerServices.GeneratedMappings")!
                .GetMethod("RunDeferred", BindingFlags.NonPublic | BindingFlags.Static)!.Invoke(null, null);
            return typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(typeof(TSource), typeof(TDestination))
                .GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null) != null;
        }
    }
}
