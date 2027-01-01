using System.Collections.Generic;
using System.Linq;
using ValueMapperUtility;
using ValueMapperUtility.Attribute;

namespace CompatibilityConsumer130
{
    public class Source
    {
        public int Id { get; set; }
        public string Name { get; set; } = "";
    }

    public class Target
    {
        public int Id { get; set; }

        [ValueMapperMapping("Name")]
        public string Title { get; set; } = "";

        [ValueMapperIgnore]
        public string Name { get; set; } = "kept";
    }

    // Calls every public member of 1.3.0, so that a changed signature fails at run time
    public static class Consumer
    {
        public static List<string> Run()
        {
            var source = new Source { Id = 1, Name = "a" };
            var items = new[] { source };
            var results = new List<string>();

            string Show(Target t) => $"{t.Id}|{t.Title}|{t.Name}";

            results.Add(Show(ValueMapper.Map<Source, Target>(source)));
            results.Add(Show(ValueMapper.Map<Source, Target>(source, (s, d) => d.Id++)));
            results.Add(ValueMapper.TryMap<Source, Target>(source, out var tried) ? Show(tried) : "failed");
            results.Add(Show(ValueMapper.MapToExisting(source, new Target())));
            results.Add(Show(ValueMapper.MapList<Source, Target>(items).Single()));
            results.Add(Show(ValueMapper.MapList<Source, Target>(items, (s, d) => d.Id++).Single()));
            var existing = new List<Target>();
            ValueMapper.MapToExistingList(items, existing);
            results.Add(Show(existing.Single()));
            results.Add(Show(ValueMapper.MapToArray<Source, Target>(items).Single()));

            var report = ValueMapper.GetMappingReport<Source, Target>();
            results.Add(string.Join(",", report.MappedProperties) + "|" + string.Join(",", report.IgnoredProperties)
                + "|" + string.Join(",", report.UnmappedProperties));

            ValueMapper.PreWarmMapping<Source, Target>();
            ValueMapper.Clear<Source, Target>();
            ValueMapper.ClearCaches();
            ValueMapper.MaxMappingDepth = ValueMapper.MaxMappingDepth;
            results.Add(ValueMapper.Map(5).ToString());

            return results;
        }
    }
}
