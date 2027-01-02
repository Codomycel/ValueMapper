#region full
using ValueMapperUtility;

namespace Examples.Overloads;

public class Account { public int Id { get; set; } public string Owner { get; set; } = ""; public string Note { get; set; } = ""; }
public class AccountDto { public int Id { get; set; } public string Owner { get; set; } = ""; public string Note { get; set; } = ""; }
public record Receipt(int Id, string Owner);

public static class Example
{
    public static void Run()
    {
        var account = new Account { Id = 7, Owner = "Asha", Note = "private" };
        var accounts = new[] { account, new Account { Id = 8, Owner = "Ravi", Note = "secret" } };
        var ignored = new HashSet<string> { nameof(AccountDto.Note) };

        // The same type in and out: the instance itself is returned
        Console.WriteLine(ReferenceEquals(account, ValueMapper.Map(account)));

        // Every method that takes a source also takes the names to leave out
        Show(ValueMapper.Map<Account, AccountDto>(account, ignored));
        Show(ValueMapper.Map<Account, AccountDto>(account, (s, d) => d.Owner += "!", ignored));
        if (ValueMapper.TryMap<Account, AccountDto>(account, out var tried, ignored))
            Show(tried);

        var existing = new AccountDto { Note = "kept" };
        ValueMapper.MapToExisting<Account, AccountDto>(account, existing, ignored);
        Show(existing);

        foreach (var dto in ValueMapper.MapList<Account, AccountDto>(accounts, ignored))
            Show(dto);
        foreach (var dto in ValueMapper.MapList<Account, AccountDto>(accounts, (s, d) => d.Owner += "?", ignored))
            Show(dto);
        foreach (var dto in ValueMapper.MapToArray<Account, AccountDto>(accounts, ignored))
            Show(dto);

        var target = new List<AccountDto>();
        ValueMapper.MapToExistingList<Account, AccountDto>(accounts, target, ignored);
        Console.WriteLine(target.Count);

        // Destinations without a parameterless constructor
        var receipt = ValueMapper.Create<Account, Receipt>(account);
        var receipts = ValueMapper.CreateList<Account, Receipt>(accounts);
        Console.WriteLine($"{receipt.Owner} {receipts.Count} {receipts[1].Id}");
        Console.WriteLine(ValueMapper.GetCreationReport<Account, Receipt>().MappedProperties.Count);
        Console.WriteLine(ValueMapper.GetMappingReport<Account, AccountDto>().MappedProperties.Count);

        // Warming, clearing and the depth limit never change a result
        ValueMapper.PreWarmMapping<Account, AccountDto>();
        ValueMapper.Clear<Account, AccountDto>();
        Show(ValueMapper.Map<Account, AccountDto>(account));
        ValueMapper.ClearCaches();
        var depth = ValueMapper.MaxMappingDepth;
        ValueMapper.MaxMappingDepth = 16;
        Show(ValueMapper.Map<Account, AccountDto>(account));
        ValueMapper.MaxMappingDepth = depth;
    }

    private static void Show(AccountDto dto) => Console.WriteLine($"{dto.Id} {dto.Owner} '{dto.Note}'");
}
#endregion
