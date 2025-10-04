import React, { useState } from 'react';
import './App.css';
import { LANGUAGES } from './languages';

function App() {
  const [image, setImage] = useState(null);
  const [preview, setPreview] = useState(null);
  const [allergy, setAllergy] = useState('');
  const [language, setLanguage] = useState('en');
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState(null);
  const [error, setError] = useState(null);

  const handleImageChange = (e) => {
    const file = e.target.files[0];
    if (file) {
      setImage(file);
      setPreview(URL.createObjectURL(file));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!image) {
      setError('Please select an image');
      return;
    }

    setLoading(true);
    setError(null);
    setResults(null);

    const formData = new FormData();
    formData.append('image', image);
    formData.append('allergy', allergy);
    formData.append('language', language);

    try {
      const response = await fetch('/api/process-image', {
        method: 'POST',
        body: formData,
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || 'Something went wrong');
      }

      setResults(data);
    } catch (error) {
      console.error('Error:', error);
      setError(error.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app-container">
      <header>
        <h1>🍽️ Food Allergy Detector</h1>
        <p>Upload a food package image to check for allergens</p>
      </header>

      <main>
        <form onSubmit={handleSubmit} className="upload-form glass">
          <div className="image-upload-container">
            <label htmlFor="fileInput" className="image-upload">
              {preview ? (
                <div className="image-preview">
                  <img src={preview} alt="Preview" />
                </div>
              ) : (
                <div className="upload-placeholder">Click to upload image</div>
              )}
              <input
                id="fileInput"
                type="file"
                accept="image/*"
                onChange={handleImageChange}
                className="file-input"
              />
            </label>
          </div>

          <div className="input-group">
            <label htmlFor="allergy">Enter your allergy:</label>
            <input
              type="text"
              id="allergy"
              value={allergy}
              onChange={(e) => setAllergy(e.target.value)}
              placeholder="e.g., peanut, gluten, lactose"
              required
            />
          </div>

          <div className="input-group">
            <label htmlFor="language">Select your preferred language:</label>
            <select
              id="language"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
            >
              {Object.entries(LANGUAGES).map(([code, name]) => (
                <option key={code} value={code}>
                  {name}
                </option>
              ))}
            </select>
          </div>

          <button type="submit" className="submit-button" disabled={loading || !image}>
            {loading ? 'Processing...' : 'Check Ingredients'}
          </button>
        </form>

        {loading && (
          <div className="loader-container">
            <div className="loader"></div>
            <p>Analyzing image...</p>
          </div>
        )}

        {error && (
          <div className="error-message">
            <p>{error}</p>
          </div>
        )}

        {results && (
          <div className="results-container">
            <div className={`result-card glass ${results.is_safe ? 'safe' : 'unsafe'}`}>
              <h2 className="result-heading">
                {results.is_safe ? '✅ Safe to Eat' : '⚠️ Allergen Alert'}
              </h2>

              <div className="result-warning">
                <p>{results.translated_warning}</p>
              </div>

              <div className="ingredients-section">
                <h3>Detected Ingredients:</h3>
                <ul className="ingredients-list">
                  {results.ingredients.map((ingredient, index) => (
                    <li
                      key={index}
                      className={
                        results.allergens_found.includes(ingredient) ? 'allergen' : ''
                      }
                    >
                      {ingredient}
                      {results.allergens_found.includes(ingredient) && ' ⚠️'}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="extracted-text">
                <h3>Extracted Text:</h3>
                <div className="text-container">
                  <p>{results.translated_text}</p>
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
