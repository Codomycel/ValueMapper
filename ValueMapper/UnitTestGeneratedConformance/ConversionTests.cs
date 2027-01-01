using System.Globalization;
using System.Reflection;
using ValueMapperUtility;

namespace UnitTestGeneratedConformance
{
    public enum Colour { Red, Green, Crimson = Red }

    [Flags]
    public enum Sides { None = 0, Left = 1, Right = 2 }

    public class TextSource
    {
        public string? ToByte { get; set; }
        public string? ToInt { get; set; }
        public string? ToDouble { get; set; }
        public string? ToDecimal { get; set; }
        public int FromInt { get; set; }
        public double FromDouble { get; set; }
        public decimal FromDecimal { get; set; }
        public Colour Colour { get; set; }
        public Sides Sides { get; set; }
        public Guid Id { get; set; }
        public TimeSpan Span { get; set; }
    }

    public class TextTarget
    {
        public byte ToByte { get; set; } = 9;
        public int ToInt { get; set; } = 9;
        public double ToDouble { get; set; } = 9;
        public decimal ToDecimal { get; set; } = 9;
        public string? FromInt { get; set; }
        public string? FromDouble { get; set; }
        public string? FromDecimal { get; set; }
        public string? Colour { get; set; }
        public string? Sides { get; set; }
        public string? Id { get; set; }
        public string? Span { get; set; }
    }

    // Conversions to and from text give what the runtime gives, which a call with an ignored set uses
    public class ConversionTests
    {
        [Fact]
        public void TextConversions_AreRegistered()
        {
            typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.CompilerServices.GeneratedMappings")!
                .GetMethod("RunDeferred", BindingFlags.NonPublic | BindingFlags.Static)!.Invoke(null, null);

            Assert.NotNull(typeof(ValueMapper).Assembly.GetType("ValueMapperUtility.GeneratedMapping`2")!
                .MakeGenericType(typeof(TextSource), typeof(TextTarget))
                .GetField("Map", BindingFlags.Public | BindingFlags.Static)!.GetValue(null));
        }

        [Theory]
        [InlineData(null, "en-US")]
        [InlineData("", "en-US")]
        [InlineData("abc", "en-US")]
        [InlineData(" 12 ", "en-US")]
        [InlineData("-1", "en-US")]
        [InlineData("99999999999999999999999999999999999999999", "en-US")]
        [InlineData("1,5", "de-DE")]
        [InlineData("1,234.5", "en-US")]
        [InlineData("1e3", "en-US")]
        public void TextConversions_MatchTheRuntime(string? text, string culture)
        {
            var source = new TextSource
            {
                ToByte = text, ToInt = text, ToDouble = text, ToDecimal = text,
                FromInt = -5, FromDouble = 2.5, FromDecimal = 3.25m,
                Colour = (Colour)7, Sides = Sides.Left | Sides.Right,
                Id = new Guid("6f9619ff-8b86-d011-b42d-00c04fc964ff"), Span = TimeSpan.FromSeconds(90)
            };
            var previous = CultureInfo.CurrentCulture;
            try
            {
                CultureInfo.CurrentCulture = new CultureInfo(culture);
                foreach (var colour in new[] { source.Colour, Colour.Green, Colour.Crimson })
                {
                    source.Colour = colour;
                    var runtime = ValueMapper.Map<TextSource, TextTarget>(source, new HashSet<string>());
                    var generated = ValueMapper.Map<TextSource, TextTarget>(source);

                    foreach (var property in typeof(TextTarget).GetProperties())
                        Assert.Equal(property.GetValue(runtime), property.GetValue(generated));
                }
            }
            finally
            {
                CultureInfo.CurrentCulture = previous;
            }
        }
    }
}
