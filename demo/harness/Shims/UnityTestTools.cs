// Placeholder for UnityEngine.TestTools so demo test files can use `[UnityTest]`
// in Unity while still compiling under the shim (where they are reported as skipped).
using System;

namespace UnityEngine.TestTools
{
    [AttributeUsage(AttributeTargets.Method)]
    public sealed class UnityTestAttribute : Attribute
    {
    }
}
