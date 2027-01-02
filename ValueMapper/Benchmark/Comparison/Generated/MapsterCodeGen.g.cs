using System;
using System.Collections.Generic;
using Benchmark.Comparison;
using Mapster.Utils;

namespace Benchmark.Comparison.Generated
{
    public partial class MapsterCodeGen : IMapsterCodeGen
    {
        /// <inheritdoc />
        public FlatDto Map(FlatSource p1)
        {
            return p1 == null ? null : new FlatDto()
            {
                Id = p1.Id,
                Name = p1.Name,
                Description = p1.Description,
                CreatedDate = p1.CreatedDate,
                IsActive = p1.IsActive,
                Price = p1.Price,
                Score = p1.Score
            };
        }
        /// <inheritdoc />
        public NestedDto Map(NestedSource p2)
        {
            return p2 == null ? null : new NestedDto()
            {
                Id = p2.Id,
                Customer = p2.Customer == null ? null : new CustomerDto()
                {
                    Id = p2.Customer.Id,
                    Name = p2.Customer.Name,
                    Address = p2.Customer.Address == null ? null : new AddressDto()
                    {
                        Street = p2.Customer.Address.Street,
                        City = p2.Customer.Address.City
                    }
                }
            };
        }
        /// <inheritdoc />
        public CollectionDto Map(CollectionSource p3)
        {
            return p3 == null ? null : new CollectionDto()
            {
                Tags = funcMain1(p3.Tags),
                Numbers = funcMain2(p3.Numbers),
                Widened = funcMain3(p3.Widened)
            };
        }
        /// <inheritdoc />
        public DictionaryDto Map(DictionarySource p7)
        {
            return p7 == null ? null : new DictionaryDto()
            {
                Counts = funcMain4(p7.Counts),
                Labels = funcMain5(p7.Labels)
            };
        }
        /// <inheritdoc />
        public ConversionDto Map(ConversionSource p11)
        {
            return p11 == null ? null : new ConversionDto()
            {
                NullableWithValue = p11.NullableWithValue == null ? null : (int?)(int)p11.NullableWithValue,
                NullableWithoutValue = p11.NullableWithoutValue == null ? null : (int?)(int)p11.NullableWithoutValue,
                ToNullable = (int?)p11.ToNullable,
                ToLong = (long)p11.ToLong,
                ToText = p11.ToText.ToString(),
                ParseToInt = p11.ParseToInt == null ? 0 : int.Parse(p11.ParseToInt),
                ToDouble = (double)p11.ToDouble,
                EnumToText = Enum<Status>.ToString(p11.EnumToText),
                GuidToText = p11.GuidToText.ToString()
            };
        }
        /// <inheritdoc />
        public List<FlatDto> Map(List<FlatSource> p12)
        {
            if (p12 == null)
            {
                return null;
            }
            List<FlatDto> result = new List<FlatDto>(p12.Count);
            
            int i = 0;
            int len = p12.Count;
            
            while (i < len)
            {
                FlatSource item = p12[i];
                result.Add(item == null ? null : new FlatDto()
                {
                    Id = item.Id,
                    Name = item.Name,
                    Description = item.Description,
                    CreatedDate = item.CreatedDate,
                    IsActive = item.IsActive,
                    Price = item.Price,
                    Score = item.Score
                });
                i++;
            }
            return result;
            
        }
        /// <inheritdoc />
        public Level1Dto Map(Level1Source p13)
        {
            return p13 == null ? null : new Level1Dto()
            {
                Value = p13.Value,
                Child = p13.Child == null ? null : new Level2Dto()
                {
                    Value = p13.Child.Value,
                    Child = p13.Child.Child == null ? null : new Level3Dto()
                    {
                        Value = p13.Child.Child.Value,
                        Child = p13.Child.Child.Child == null ? null : new Level4Dto()
                        {
                            Value = p13.Child.Child.Child.Value,
                            Child = p13.Child.Child.Child.Child == null ? null : new Level5Dto()
                            {
                                Value = p13.Child.Child.Child.Child.Value,
                                Name = p13.Child.Child.Child.Child.Name
                            }
                        }
                    }
                }
            };
        }
        /// <inheritdoc />
        public OrderDto Map(OrderSource p14)
        {
            return p14 == null ? null : new OrderDto()
            {
                Id = p14.Id,
                Placed = p14.Placed,
                Status = p14.Status,
                Customer = p14.Customer == null ? null : new CustomerDto()
                {
                    Id = p14.Customer.Id,
                    Name = p14.Customer.Name,
                    Address = p14.Customer.Address == null ? null : new AddressDto()
                    {
                        Street = p14.Customer.Address.Street,
                        City = p14.Customer.Address.City
                    }
                },
                Lines = funcMain7(p14.Lines)
            };
        }
        /// <inheritdoc />
        public GraphDto Map(GraphSource p16)
        {
            return p16 == null ? null : new GraphDto() {Orders = funcMain8(p16.Orders)};
        }
        /// <inheritdoc />
        public RenamedDto Map(RenamedSource p20)
        {
            return p20 == null ? null : new RenamedDto()
            {
                Id = p20.UserId,
                DisplayName = p20.FullName,
                Email = p20.Email
            };
        }
        /// <inheritdoc />
        public NullableDto Map(NullableSource p21)
        {
            return p21 == null ? null : new NullableDto()
            {
                Number = p21.Number == null ? null : (int?)(int)p21.Number,
                Missing = p21.Missing == null ? null : (int?)(int)p21.Missing,
                When = p21.When == null ? null : (DateTime?)(DateTime)p21.When,
                Amount = p21.Amount == null ? null : (decimal?)(decimal)p21.Amount,
                Flag = p21.Flag == null ? null : (bool?)(bool)p21.Flag
            };
        }
        /// <inheritdoc />
        public FlatDto[] Map(FlatSource[] p22)
        {
            if (p22 == null)
            {
                return null;
            }
            FlatDto[] result = new FlatDto[p22.Length];
            
            int v = 0;
            
            int i = 0;
            int len = p22.Length;
            
            while (i < len)
            {
                FlatSource item = p22[i];
                result[v++] = item == null ? null : new FlatDto()
                {
                    Id = item.Id,
                    Name = item.Name,
                    Description = item.Description,
                    CreatedDate = item.CreatedDate,
                    IsActive = item.IsActive,
                    Price = item.Price,
                    Score = item.Score
                };
                i++;
            }
            return result;
            
        }
        
        private List<string> funcMain1(List<string> p4)
        {
            if (p4 == null)
            {
                return null;
            }
            List<string> result = new List<string>(p4.Count);
            
            int i = 0;
            int len = p4.Count;
            
            while (i < len)
            {
                string item = p4[i];
                result.Add(item);
                i++;
            }
            return result;
            
        }
        
        private int[] funcMain2(int[] p5)
        {
            if (p5 == null)
            {
                return null;
            }
            int[] result = new int[p5.Length];
            Array.Copy(p5, 0, result, 0, p5.Length);
            return result;
            
        }
        
        private List<long> funcMain3(List<int> p6)
        {
            if (p6 == null)
            {
                return null;
            }
            List<long> result = new List<long>(p6.Count);
            
            int i = 0;
            int len = p6.Count;
            
            while (i < len)
            {
                int item = p6[i];
                result.Add((long)item);
                i++;
            }
            return result;
            
        }
        
        private Dictionary<string, int> funcMain4(Dictionary<string, int> p8)
        {
            if (p8 == null)
            {
                return null;
            }
            Dictionary<string, int> result = new Dictionary<string, int>();
            
            if (object.ReferenceEquals(p8, result))
            {
                return result;
            }
            
            IEnumerator<KeyValuePair<string, int>> enumerator = p8.GetEnumerator();
            
            try
            {
                while (enumerator.MoveNext())
                {
                    KeyValuePair<string, int> kvp = enumerator.Current;
                    
                    string key = kvp.Key;
                    result[key] = kvp.Value;
                }
            }
            finally
            {
                if (enumerator != null)
                {
                    enumerator.Dispose();
                }
            }
            
            return result;
            
        }
        
        private Dictionary<int, string> funcMain5(Dictionary<int, string> p9)
        {
            if (p9 == null)
            {
                return null;
            }
            Dictionary<int, string> result = new Dictionary<int, string>(p9.Count);
            
            ICollection<KeyValuePair<int, string>> list = result;
            
            IEnumerator<KeyValuePair<int, string>> enumerator = p9.GetEnumerator();
            
            try
            {
                while (enumerator.MoveNext())
                {
                    KeyValuePair<int, string> item = enumerator.Current;
                    list.Add(funcMain6(item));
                }
            }
            finally
            {
                if (enumerator != null)
                {
                    enumerator.Dispose();
                }
            }
            return result;
            
        }
        
        private List<LineDto> funcMain7(List<LineSource> p15)
        {
            if (p15 == null)
            {
                return null;
            }
            List<LineDto> result = new List<LineDto>(p15.Count);
            
            int i = 0;
            int len = p15.Count;
            
            while (i < len)
            {
                LineSource item = p15[i];
                result.Add(item == null ? null : new LineDto()
                {
                    ProductId = item.ProductId,
                    Product = item.Product,
                    Quantity = item.Quantity,
                    Price = item.Price
                });
                i++;
            }
            return result;
            
        }
        
        private List<OrderDto> funcMain8(List<OrderSource> p17)
        {
            if (p17 == null)
            {
                return null;
            }
            List<OrderDto> result = new List<OrderDto>(p17.Count);
            
            int i = 0;
            int len = p17.Count;
            
            while (i < len)
            {
                OrderSource item = p17[i];
                result.Add(funcMain9(item));
                i++;
            }
            return result;
            
        }
        
        private KeyValuePair<int, string> funcMain6(KeyValuePair<int, string> p10)
        {
            KeyValuePair<int, string> result = new KeyValuePair<int, string>(p10.Key, p10.Value != null ? p10.Value : default(string)) {};
            return result;
            
        }
        
        private OrderDto funcMain9(OrderSource p18)
        {
            return p18 == null ? null : new OrderDto()
            {
                Id = p18.Id,
                Placed = p18.Placed,
                Status = p18.Status,
                Customer = p18.Customer == null ? null : new CustomerDto()
                {
                    Id = p18.Customer.Id,
                    Name = p18.Customer.Name,
                    Address = p18.Customer.Address == null ? null : new AddressDto()
                    {
                        Street = p18.Customer.Address.Street,
                        City = p18.Customer.Address.City
                    }
                },
                Lines = funcMain10(p18.Lines)
            };
        }
        
        private List<LineDto> funcMain10(List<LineSource> p19)
        {
            if (p19 == null)
            {
                return null;
            }
            List<LineDto> result = new List<LineDto>(p19.Count);
            
            int i = 0;
            int len = p19.Count;
            
            while (i < len)
            {
                LineSource item = p19[i];
                result.Add(item == null ? null : new LineDto()
                {
                    ProductId = item.ProductId,
                    Product = item.Product,
                    Quantity = item.Quantity,
                    Price = item.Price
                });
                i++;
            }
            return result;
            
        }
    }
}