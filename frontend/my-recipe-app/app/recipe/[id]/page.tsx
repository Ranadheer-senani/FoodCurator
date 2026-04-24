"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

export default function RecipePage() {
  const { id } = useParams();
  const [recipe, setRecipe] = useState<any>(null);

  useEffect(() => {
    fetch(`http://127.0.0.1:8000/recipe/${id}`)
      .then(res => res.json())
      .then(setRecipe);
  }, [id]);

  if (!recipe) return <div>Loading...</div>;

  const markCooked = async () => {
  const rating = prompt("Rate this recipe (1-5)");
  
  await fetch("http://127.0.0.1:8000/interact", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      user_id: 1,
      recipe_id: recipe.id,
      action: "cook",
      value: { rating: Number(rating) }
    })
  });
};

  return (
    <div className="p-6 max-w-2xl mx-auto">
      <h1 className="text-2xl font-bold mb-4">{recipe.title}</h1>

      <h2 className="font-semibold mt-4">Ingredients</h2>
      <pre className="text-sm whitespace-pre-wrap">
        {recipe.ingredients}
      </pre>

      <h2 className="font-semibold mt-4">Directions</h2>
      <pre className="text-sm whitespace-pre-wrap">
        {recipe.directions}
      </pre>

      <div className="mt-6 space-x-2">
        <button onClick={() => markCooked()} className="bg-green-600 text-white px-4 py-2 rounded">
          ✅ Cooked
        </button>

        <button className="bg-blue-500 text-white px-4 py-2 rounded">
          💾 Save
        </button>
      </div>
    </div>
  );
}