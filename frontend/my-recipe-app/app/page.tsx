"use client";

import { useEffect, useState } from "react";

export default function FeedPage() {
  const [recipes, setRecipes] = useState([]);

  useEffect(() => {
    fetch("http://127.0.0.1:8000/feed?user_id=1")
      .then(res => res.json())
      .then(data => setRecipes(data));
  }, []);

  const sendAction = async (recipeId: number, action: string) => {
  await fetch("http://127.0.0.1:8000/interact", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      user_id: 1,
      recipe_id: recipeId,
      action: action,
      value: {}
      })
    });
  };

const [selected, setSelected] = useState<string[]>([]);
const [suggestions, setSuggestions] = useState<string[]>([]);

useEffect(() => {
  fetch("http://127.0.0.1:8000/ingredients/suggest")
    .then(res => res.json())
    .then(setSuggestions);
}, []);

const toggle = (item: string) => {
  if (selected.includes(item)) {
    setSelected(selected.filter(i => i !== item));
  } else if (selected.length < 3) {
    setSelected([...selected, item]);
  }
};

const search = async () => {
  const res = await fetch("http://127.0.0.1:8000/search", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      user_id: 1,
      ingredients: selected
    })
  });

  const data = await res.json();
  console.log(data);
};

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">For You</h1>
      <div className="p-4">
  <h2>Select up to 3 ingredients</h2>

  <div className="flex flex-wrap gap-2 mt-2">
    {suggestions.map(item => (
      <button
        key={item}
        onClick={() => toggle(item)}
        className={`px-3 py-1 rounded ${
          selected.includes(item) ? "bg-green-500 text-black" : "bg-gray-200"
        }`}
      >
        {item}
      </button>
    ))}
  </div>

  <button
    onClick={search}
    className="mt-4 bg-blue-500 text-white px-4 py-2 rounded"
  >
    Find Recipes
  </button>
</div>
      <div className="space-y-4">
        {recipes.map((r: any) => (
          <div key={r.id} className="border p-4 rounded">
            <h2 className="font-semibold">{r.title}</h2>
            <p className="text-sm text-gray-600 line-clamp-3">
              {r.ingredients}
            </p>

            <div className="mt-2 space-x-2">
              <button onClick={() => sendAction(r.id, "save")} className="bg-blue-500 text-white px-3 py-1 rounded">
                Save
              </button>
              <button onClick={() => sendAction(r.id, "skip")} className="bg-red-300 px-3 py-1 rounded">
                Skip
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}