#region full
using ValueMapperUtility;
using ValueMapperUtility.Attribute;

namespace Examples.Attributes;

public class User
{
    public string FullName { get; set; } = "";
    public string Token { get; set; } = "";
}

public class UserProfile
{
    [ValueMapperMapping("FullName")]
    public string DisplayName { get; set; } = "";

    [ValueMapperIgnore]
    public string Token { get; set; } = "not copied";
}

public static class Example
{
    public static void Run()
    {
        var profile = ValueMapper.Map<User, UserProfile>(new User { FullName = "Ravi Kumar", Token = "abc" });

        Console.WriteLine(profile.DisplayName);
        Console.WriteLine(profile.Token);
    }
}
#endregion
