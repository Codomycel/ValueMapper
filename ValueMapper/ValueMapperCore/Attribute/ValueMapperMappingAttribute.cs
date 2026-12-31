namespace ValueMapperUtility.Attribute
{
    /// <summary>
    /// Applied to a <b>destination</b> property to map it from a differently-named source property.
    /// </summary>
    /// <remarks>
    /// Normally placed on the destination class.
    /// The mapper reads <see cref="SourcePropertyName"/> and copies the value of that
    /// source property into the annotated destination property.
    ///
    /// <example>
    /// <code>
    /// // Source has "FirstName"; destination uses "GivenName"
    /// public class Destination
    /// {
    ///     [ValueMapperMapping("FirstName")]
    ///     public string GivenName { get; set; }
    /// }
    /// </code>
    /// </example>
    ///
    /// On a source property the attribute names the destination property instead. Prefer the destination.
    /// </remarks>
    [AttributeUsage(AttributeTargets.Property)]
    public class ValueMapperMappingAttribute : System.Attribute
    {
        /// <summary>
        /// The name of the source property whose value will be copied into the
        /// annotated destination property.
        /// </summary>
        public string SourcePropertyName { get; }

        /// <param name="sourcePropertyName">
        /// The exact name of the source property to read from (case-insensitive match).
        /// </param>
        public ValueMapperMappingAttribute(string sourcePropertyName)
        {
            SourcePropertyName = sourcePropertyName;
        }
    }
} 