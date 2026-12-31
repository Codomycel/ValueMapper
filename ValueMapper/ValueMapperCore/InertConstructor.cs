using System;
using System.Collections.Generic;
using System.Reflection;

namespace ValueMapperUtility
{
    // Recognises constructors that only store constants, empty framework collections and objects
    // whose constructors are of the same kind. They can
    // neither throw (short of running out of memory) nor call back into the mapper, so the second
    // tier needs no exception handling or depth counting around them. Anything unrecognised is
    // assumed to run user code.
    internal static class InertConstructor
    {
        public static bool Is(Type type)
        {
            var constructor = type.GetConstructor(Type.EmptyTypes);
            return constructor != null && IsInert(constructor, 0);
        }

        // Also ends the recursion for a type whose constructor creates another of itself
        private const int MaxNesting = 16;

        private static bool IsInert(ConstructorInfo constructor, int nesting)
        {
            var declaring = constructor.DeclaringType!;
            if (declaring == typeof(object))
                return true;

            if (nesting > MaxNesting)
                return false;

            // A static constructor may not have run yet, and can throw
            if (declaring.TypeInitializer != null)
                return false;

            var il = constructor.GetMethodBody()?.GetILAsByteArray();
            if (il == null || constructor.GetMethodBody()!.ExceptionHandlingClauses.Count > 0)
                return false;

            var typeArguments = declaring.IsGenericType ? declaring.GetGenericArguments() : null;

            // The evaluation stack, true where it holds the object under construction. Fields may
            // only be stored into that object: any other target could be null
            var stack = new Stack<bool>();

            for (var i = 0; i < il.Length;)
            {
                var code = il[i++];
                switch (code)
                {
                    case 0x00: // nop
                        break;

                    case 0x02: // ldarg.0
                        stack.Push(true);
                        break;

                    case 0x14: // ldnull
                    case >= 0x15 and <= 0x1E: // ldc.i4.m1 to ldc.i4.8
                        stack.Push(false);
                        break;

                    case >= 0x69 and <= 0x6C: // conv.i4, conv.i8, conv.r4, conv.r8
                        break;

                    case 0x1F: // ldc.i4.s
                        stack.Push(false);
                        i += 1;
                        break;

                    case 0x20: // ldc.i4
                    case 0x22: // ldc.r4
                    case 0x72: // ldstr
                        stack.Push(false);
                        i += 4;
                        break;

                    case 0x21: // ldc.i8
                    case 0x23: // ldc.r8
                        stack.Push(false);
                        i += 8;
                        break;

                    case 0x7E: // ldsfld: string.Empty only
                        var field = constructor.Module.ResolveField(BitConverter.ToInt32(il, i), typeArguments, null);
                        if (field?.DeclaringType != typeof(string))
                            return false;
                        stack.Push(false);
                        i += 4;
                        break;

                    case 0x7D: // stfld
                        if (stack.Count < 2)
                            return false;
                        stack.Pop();
                        if (!stack.Pop())
                            return false;
                        i += 4;
                        break;

                    case 0x28: // call: the base constructor
                    case 0x73: // newobj: an empty framework collection or another inert object
                        var method = constructor.Module.ResolveMethod(BitConverter.ToInt32(il, i), typeArguments, null);
                        if (method is not ConstructorInfo called || called.GetParameters().Length != 0)
                            return false;
                        if (code == 0x28)
                        {
                            if (stack.Count == 0 || !stack.Pop() ||
                                called.DeclaringType != declaring.BaseType || !IsInert(called, nesting + 1))
                                return false;
                        }
                        else if (!IsFrameworkCollection(called.DeclaringType!) && !IsInert(called, nesting + 1))
                        {
                            return false;
                        }
                        else
                        {
                            stack.Push(false);
                        }

                        i += 4;
                        break;

                    case 0x2A: // ret
                        break;

                    default:
                        return false;
                }
            }

            return true;
        }

        private static bool IsFrameworkCollection(Type type)
        {
            if (!type.IsGenericType)
                return false;

            var definition = type.GetGenericTypeDefinition();
            return definition == typeof(List<>) || definition == typeof(Dictionary<,>) ||
                   definition == typeof(HashSet<>);
        }
    }
}
