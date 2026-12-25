//! One function for C, and a program that calls it, to try `native.yml`.

/// The answer.
#[no_mangle]
pub extern "C" fn shared_c_demo_answer() -> i32 {
    42
}
