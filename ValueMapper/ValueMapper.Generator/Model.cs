using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.Text;

namespace ValueMapperUtility.Generator
{
    // Pipeline models hold strings and value-equal lists only, so that unchanged pairs stay cached

    internal sealed class EquatableList<T> : IEquatable<EquatableList<T>>, IEnumerable<T> where T : IEquatable<T>
    {
        private readonly T[] _items;

        public EquatableList(T[] items) => _items = items;

        public int Count => _items.Length;

        public bool Equals(EquatableList<T>? other) => other != null && _items.SequenceEqual(other._items);

        public override bool Equals(object? obj) => Equals(obj as EquatableList<T>);

        public override int GetHashCode() => _items.Aggregate(17, (hash, item) => unchecked(hash * 31 + item.GetHashCode()));

        public IEnumerator<T> GetEnumerator() => ((IEnumerable<T>)_items).GetEnumerator();

        IEnumerator IEnumerable.GetEnumerator() => _items.GetEnumerator();
    }

    internal sealed class Assignment : IEquatable<Assignment>
    {
        public Assignment(string destination, string source, string? convert, NestedObject? nested = null, CollectionCopy? copy = null)
        {
            Nested = nested;
            Copy = copy;
            Destination = destination;
            Source = source;
            Convert = convert;
        }

        public string Destination { get; }
        public string Source { get; }
        public string? Convert { get; } // a System.Convert method, or null for a plain copy
        public NestedObject? Nested { get; } // an object constructed from the source property
        public CollectionCopy? Copy { get; } // a new collection filled from the source property

        public bool Equals(Assignment? other)
            => other != null && other.Destination == Destination && other.Source == Source && other.Convert == Convert &&
               Equals(other.Nested, Nested) && Equals(other.Copy, Copy);

        public override bool Equals(object? obj) => Equals(obj as Assignment);

        public override int GetHashCode() => Destination.GetHashCode() ^ Source.GetHashCode();
    }

    internal enum CopyKind
    {
        List,
        Array,
        Dictionary,
        WidenedList,
        Elements // a list of objects
    }

    // How Assignment.Convert says what to do with the value
    internal static class Conversion
    {
        public const string Widen = "To"; // followed by the target's name, as on System.Convert
        public const string Parse = "parse:"; // followed by the number type
        public const string Name = "name:"; // followed by the enum type, which has no Flags
        public const string Number = "number";
        public const string Text = "text"; // ToString() cannot fail
    }

    internal sealed class CollectionCopy : IEquatable<CollectionCopy>
    {
        public CollectionCopy(CopyKind kind, string typeArguments, string? sourceElement = null, string? convert = null, bool spans = false,
            NestedObject? element = null, bool elementCanThrow = false)
        {
            Element = element;
            ElementCanThrow = elementCanThrow;
            Spans = spans;
            Kind = kind;
            TypeArguments = typeArguments;
            SourceElement = sourceElement;
            Convert = convert;
        }

        public CopyKind Kind { get; }
        public string TypeArguments { get; } // of the new collection
        public string? SourceElement { get; } // WidenedList and Elements
        public string? Convert { get; } // WidenedList only
        public bool Spans { get; } // WidenedList only: the target framework can size a list in place

        public NestedObject? Element { get; } // Elements only
        public bool ElementCanThrow { get; } // its constructor

        public bool Equals(CollectionCopy? other)
            => other != null && other.Kind == Kind && other.TypeArguments == TypeArguments &&
               other.SourceElement == SourceElement && other.Convert == Convert && other.Spans == Spans &&
               Equals(other.Element, Element) && other.ElementCanThrow == ElementCanThrow;

        public override bool Equals(object? obj) => Equals(obj as CollectionCopy);

        public override int GetHashCode() => (int)Kind ^ TypeArguments.GetHashCode();
    }

    internal sealed class NestedObject : IEquatable<NestedObject>
    {
        public NestedObject(string typeName, EquatableList<Assignment> assignments)
        {
            TypeName = typeName;
            Assignments = assignments;
        }

        public string TypeName { get; }
        public EquatableList<Assignment> Assignments { get; }

        public bool Equals(NestedObject? other)
            => other != null && other.TypeName == TypeName && other.Assignments.Equals(Assignments);

        public override bool Equals(object? obj) => Equals(obj as NestedObject);

        public override int GetHashCode() => TypeName.GetHashCode();
    }

    internal sealed class CallLocation : IEquatable<CallLocation>
    {
        public CallLocation(Location location)
        {
            var line = location.GetLineSpan();
            Path = line.Path;
            Span = location.SourceSpan;
            Lines = line.Span;
        }

        public string Path { get; }
        public TextSpan Span { get; }
        public LinePositionSpan Lines { get; }

        public Location ToLocation() => Location.Create(Path, Span, Lines);

        public bool Equals(CallLocation? other) => other != null && other.Path == Path && other.Span == Span && other.Lines.Equals(Lines);

        public override bool Equals(object? obj) => Equals(obj as CallLocation);

        public override int GetHashCode() => Path.GetHashCode() ^ Span.GetHashCode();
    }

    internal sealed class PairModel : IEquatable<PairModel>
    {
        public PairModel(string sourceName, string destinationName, EquatableList<Assignment> assignments,
            string? fallbackReason, CallLocation? location, bool constructorCanThrow, int depth, bool referenceSource,
            EquatableList<Assignment>? arguments = null)
        {
            Arguments = arguments;
            ReferenceSource = referenceSource;
            Depth = depth;
            ConstructorCanThrow = constructorCanThrow;
            SourceName = sourceName;
            DestinationName = destinationName;
            Assignments = assignments;
            FallbackReason = fallbackReason;
            Location = location;
        }

        public string SourceName { get; } // fully qualified
        public string DestinationName { get; }
        public EquatableList<Assignment> Assignments { get; }
        public string? FallbackReason { get; }
        public CallLocation? Location { get; }
        public bool ConstructorCanThrow { get; }
        public int Depth { get; } // levels of nesting between differing types
        public EquatableList<Assignment>? Arguments { get; } // constructor arguments, in order; null for new()
        public bool HasNested => Assignments.Any(a => a.Nested != null);
        public bool HasCollections => Assignments.Any(a => a.Copy != null);
        public bool HasElements => Assignments.Any(a => a.Copy?.Kind == CopyKind.Elements);
        public bool ReferenceSource { get; } // its values can be null

        public string Key => SourceName + "|" + DestinationName;
        public string Id => Hash.Of(Key);

        public PairModel WithoutLocation()
            => new PairModel(SourceName, DestinationName, Assignments, FallbackReason, null, ConstructorCanThrow, Depth, ReferenceSource, Arguments);

        public PairModel At(CallLocation location)
            => new PairModel(SourceName, DestinationName, Assignments, FallbackReason, location, ConstructorCanThrow, Depth, ReferenceSource, Arguments);

        public bool Equals(PairModel? other)
            => other != null && other.SourceName == SourceName && other.DestinationName == DestinationName &&
               other.FallbackReason == FallbackReason &&
               other.ConstructorCanThrow == ConstructorCanThrow && other.Depth == Depth &&
               other.ReferenceSource == ReferenceSource && other.Assignments.Equals(Assignments) &&
               Equals(other.Arguments, Arguments) && Equals(other.Location, Location);

        public override bool Equals(object? obj) => Equals(obj as PairModel);

        public override int GetHashCode() => Key.GetHashCode();
    }

    internal static class Hash
    {
        // FNV-1a: the same on every machine and run, unlike string.GetHashCode
        public static string Of(string text)
        {
            var hash = 14695981039346656037UL;
            foreach (var c in text)
                hash = unchecked((hash ^ c) * 1099511628211UL);
            return hash.ToString("x16");
        }
    }
}
