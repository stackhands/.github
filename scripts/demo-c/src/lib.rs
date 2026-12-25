//! One function for C, to try `c-library.yml`.

/// The answer.
#[no_mangle]
pub extern "C" fn shared_c_demo_answer() -> i32 {
    42
}
