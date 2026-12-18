use leptos::*;
#[component]
pub fn Home() -> impl IntoView {
    view! {
        <p class="kicker">"✨ Research atlas"</p> // expect: emoji-ui
        <h2>"Unleash your research"</h2> // expect: buzzword
    }
}
