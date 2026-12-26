namespace ValueMapperUtility.Attribute
{
    /// <summary>
    /// Applied to a <b>destination</b> property to suppress mapping for that property.
    /// The property is left at its default value regardless of any matching source property.
    /// </summary>
    [AttributeUsage(AttributeTargets.Property)]
    public class ValueMapperIgnoreAttribute : System.Attribute
    {
    }
} 